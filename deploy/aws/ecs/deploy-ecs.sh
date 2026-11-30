#!/usr/bin/env bash
# Build the image, push it to ECR and run it as an ECS Fargate service.
#
#   AWS_REGION=us-west-2 ./deploy/aws/ecs/deploy-ecs.sh            # from the repo root
#
# Needs: AWS CLI v2 (logged in), Docker, envsubst (gettext). Uses the account's default VPC
# unless SUBNETS and SECURITY_GROUP are set. Re-running it rolls out a new image.
set -euo pipefail

: "${AWS_REGION:?set AWS_REGION, e.g. us-west-2}"
CLUSTER="${CLUSTER:-dapp-dashboard}"
SERVICE="${SERVICE:-dapp-dashboard}"
REPO="${REPO:-dapp-dashboard}"
IMAGE_TAG="${IMAGE_TAG:-$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M)}"
AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
export AWS_REGION AWS_ACCOUNT_ID IMAGE_TAG
here="$(cd "$(dirname "$0")" && pwd)"

echo "==> ECR repository ${REPO}"
aws ecr describe-repositories --repository-names "$REPO" --region "$AWS_REGION" >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name "$REPO" --region "$AWS_REGION" --image-scanning-configuration scanOnPush=true >/dev/null

echo "==> build and push ${REGISTRY}/${REPO}:${IMAGE_TAG}"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$REGISTRY"
docker build --platform linux/amd64 -t "${REGISTRY}/${REPO}:${IMAGE_TAG}" -t "${REGISTRY}/${REPO}:latest" .
docker push "${REGISTRY}/${REPO}:${IMAGE_TAG}"
docker push "${REGISTRY}/${REPO}:latest"

echo "==> task execution role"
aws iam get-role --role-name ecsTaskExecutionRole >/dev/null 2>&1 || {
  aws iam create-role --role-name ecsTaskExecutionRole --assume-role-policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
  aws iam attach-role-policy --role-name ecsTaskExecutionRole --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
  aws iam put-role-policy --role-name ecsTaskExecutionRole --policy-name create-log-group --policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"logs:CreateLogGroup","Resource":"*"}]}'
  sleep 10   # let IAM propagate
}

echo "==> task definition"
TD_ARN="$(envsubst < "$here/task-definition.json" > /tmp/dapp-td.json && \
  aws ecs register-task-definition --cli-input-json file:///tmp/dapp-td.json --region "$AWS_REGION" \
  --query 'taskDefinition.taskDefinitionArn' --output text)"

echo "==> cluster ${CLUSTER}"
aws ecs describe-clusters --clusters "$CLUSTER" --region "$AWS_REGION" --query 'clusters[?status==`ACTIVE`].clusterName' --output text | grep -q "$CLUSTER" \
  || aws ecs create-cluster --cluster-name "$CLUSTER" --region "$AWS_REGION" >/dev/null

if [ -z "${SUBNETS:-}" ] || [ -z "${SECURITY_GROUP:-}" ]; then
  VPC="$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text --region "$AWS_REGION")"
  SUBNETS="$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC" --query 'Subnets[].SubnetId' --output text --region "$AWS_REGION" | tr '\t' ',')"
  SECURITY_GROUP="$(aws ec2 describe-security-groups --filters Name=group-name,Values=dapp-dashboard Name=vpc-id,Values="$VPC" --query 'SecurityGroups[0].GroupId' --output text --region "$AWS_REGION")"
  if [ "$SECURITY_GROUP" = "None" ]; then
    SECURITY_GROUP="$(aws ec2 create-security-group --group-name dapp-dashboard --description 'DApp dashboard :8000' --vpc-id "$VPC" --query GroupId --output text --region "$AWS_REGION")"
    aws ec2 authorize-security-group-ingress --group-id "$SECURITY_GROUP" --protocol tcp --port 8000 --cidr 0.0.0.0/0 --region "$AWS_REGION"
  fi
fi
NET="awsvpcConfiguration={subnets=[${SUBNETS}],securityGroups=[${SECURITY_GROUP}],assignPublicIp=ENABLED}"

echo "==> service ${SERVICE}"
if aws ecs describe-services --cluster "$CLUSTER" --services "$SERVICE" --region "$AWS_REGION" --query 'services[?status==`ACTIVE`].serviceName' --output text | grep -q "$SERVICE"; then
  aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" --task-definition "$TD_ARN" --force-new-deployment --region "$AWS_REGION" >/dev/null
else
  aws ecs create-service --cluster "$CLUSTER" --service-name "$SERVICE" --task-definition "$TD_ARN" --desired-count 1 \
    --launch-type FARGATE --network-configuration "$NET" --region "$AWS_REGION" >/dev/null
fi

echo "==> waiting for the service to settle (a few minutes)"
aws ecs wait services-stable --cluster "$CLUSTER" --services "$SERVICE" --region "$AWS_REGION"
TASK="$(aws ecs list-tasks --cluster "$CLUSTER" --service-name "$SERVICE" --query 'taskArns[0]' --output text --region "$AWS_REGION")"
ENI="$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK" --region "$AWS_REGION" --query "tasks[0].attachments[0].details[?name=='networkInterfaceId'].value" --output text)"
IP="$(aws ec2 describe-network-interfaces --network-interface-ids "$ENI" --query 'NetworkInterfaces[0].Association.PublicIp' --output text --region "$AWS_REGION")"
echo "Dashboard: http://${IP}:8000   API docs: http://${IP}:8000/docs"
