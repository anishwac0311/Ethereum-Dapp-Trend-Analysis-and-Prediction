# Deploying the DApp dashboard

The final deliverable is one web application: the **dashboard** and its **backend APIs**, with the **curated dataset** included. It runs as a single container on port 8000.

| Path | What it serves |
|------|----------------|
| `/` | The dashboard: Explore (market, every DApp, data tables), the six research Questions, the Model page, and Play (*You vs the model*) |
| `/explorer/` | The dataset explorer: raw tables, v1 vs v2 comparison, schema (React) |
| `/api/...` | Data APIs over the curated dataset (DuckDB in memory) and model APIs (`/api/model/...`) |
| `/docs` | Interactive API documentation (OpenAPI) |
| `/api/health` | Health check for load balancers and ECS |

There are three ways to deploy it, from simplest to the preferred AWS setup:

1. [From the GitHub repo](#1-from-the-github-repo) (Python, no container)
2. [Docker image](#2-docker-image)
3. [AWS: AMI and ECS cluster](#3-aws-ami-and-ecs-cluster) (preferred), or [ECS Fargate](#3b-ecs-fargate-without-an-ami) from the same image

---

## What is in the package

| Folder | Contents | Size |
|--------|----------|------|
| `dapp_data_v2/` | **The curated dataset** (v2, application-contract usage): registry, contract map, monthly panel, lifecycle, category and concentration tables, cohort retention | ~78 MB |
| `dapp_data/` | The first dataset version (v1, token-contract activity), kept for the explorer's v1 vs v2 comparison | ~12 MB |
| `demo/site/` | The dashboard (static HTML, CSS, JS; data pre-built into `data.js` and `data_more.js`) | ~2 MB |
| `dashboard/backend/` | FastAPI app: data APIs, model APIs, static file serving | |
| `dashboard/backend/model_data/` | The model's outputs the API serves: out-of-fold predictions, 2025 forecasts, scores | <100 KB |
| `dashboard/frontend/` | The dataset explorer (React + Vite), built at image build time | |

Only files tracked in git are packaged. The local DuckDB databases (`*.duckdb`, about 11 GB) are build inputs, not needed at runtime, and are excluded by `.gitignore` and `.dockerignore`.

What each table and column means: open **Explore › The data tables** in the running dashboard, or `dashboard/backend/dictionary.py`.

---

## 1. From the GitHub repo

Needs Python 3.10+ and Node 20.19+ (Node only to build the explorer).

```bash
git clone https://github.com/anishwac0311/Ethereum-Dapp-Trend-Analysis-and-Prediction.git
cd Ethereum-Dapp-Trend-Analysis-and-Prediction

python -m venv .venv
source .venv/bin/activate                    # Windows: .venv\Scripts\activate
pip install -r dashboard/backend/requirements.txt

# optional: the dataset explorer at /explorer/
cd dashboard/frontend && npm ci && npm run build:explorer && cd ../..

cd dashboard/backend
DASH_WATCH=0 uvicorn app:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000>. On Windows PowerShell set the variable with `$env:DASH_WATCH="0"` first.

The dashboard alone (no APIs, no explorer) is static and also runs from any web server:

```bash
python -m http.server 8765 --directory demo/site
```

That is how the public copy is hosted on Vercel (`cd demo/site && vercel deploy --prod`). Without the backend, the dashboard hides the links to the explorer and the API docs.

---

## 2. Docker image

Needs Docker. From the repo root:

```bash
docker build -t dapp-dashboard .
docker run -d --name dapp-dashboard -p 8000:8000 dapp-dashboard
```

Or `docker compose up --build`. Open <http://localhost:8000>.

- Image: about 770 MB (Python 3.12 slim, DuckDB, pandas, the dataset). Memory at runtime: about 300 MB; give it at least 1 GB.
- Built in two stages: Node builds the explorer, then the Python runtime copies the explorer, the site, the backend and the dataset.
- Runs as a non-root user and has a Docker `HEALTHCHECK` on `/api/health`.
- To hand over the image as a file: `docker save dapp-dashboard | gzip > dapp-dashboard.tar.gz`, then `docker load < dapp-dashboard.tar.gz` on the target machine.

### Settings (environment variables)

| Variable | Default in image | Meaning |
|----------|------------------|---------|
| `PORT` | `8000` | Port uvicorn listens on |
| `DASH_WATCH` | `0` | `1` reloads the data when the CSVs change (for local pipeline runs) |
| `DAPP_ROOT` | `/app` | Folder holding `dapp_data/` and `dapp_data_v2/` |
| `SITE_DIR` | `/app/site` | The dashboard's static files |
| `EXPLORER_DIR` | `/app/explorer` | The built dataset explorer |
| `MODEL_DATA` | `backend/model_data` | The model outputs served by `/api/model/*` |

To serve a newer dataset without rebuilding, mount it: `docker run -v /data/dapp_data_v2:/app/dapp_data_v2:ro ...`.

---

## 3. AWS: AMI and ECS cluster

The preferred setup. Packer bakes an AMI from Amazon's **ECS-optimized Amazon Linux 2023** image, with the dashboard image already loaded. A CloudFormation stack then starts an **ECS cluster** whose EC2 instances boot from that AMI and run the dashboard as an ECS service. The image is baked in, so no container registry is needed.

Files: `deploy/aws/ami/` (`dapp-dashboard.pkr.hcl`, `ecs-cluster.yml`, `dapp-dashboard.service`).

You need: AWS CLI v2 with credentials, [Packer](https://developer.hashicorp.com/packer/install) 1.9+, Docker, and a VPC with a public subnet (the default VPC works).

### Step 1: build the image and save it

```bash
docker build --platform linux/amd64 -t dapp-dashboard:latest .
docker save dapp-dashboard:latest | gzip > deploy/aws/ami/dapp-dashboard.tar.gz
```

### Step 2: bake the AMI

```bash
packer init deploy/aws/ami
packer build -var region=us-west-2 deploy/aws/ami/dapp-dashboard.pkr.hcl
```

Packer starts a temporary instance, loads the image, sets `ECS_IMAGE_PULL_BEHAVIOR=prefer-cached` so ECS uses the baked copy, installs a standalone systemd unit (off by default), and prints the AMI id (`ami-...`). It takes about 10 minutes.

### Step 3: start the ECS cluster

```bash
aws cloudformation deploy --region us-west-2 \
  --stack-name dapp-dashboard \
  --template-file deploy/aws/ami/ecs-cluster.yml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
      AmiId=ami-0123456789abcdef0 \
      VpcId=vpc-0123456789abcdef0 \
      SubnetIds=subnet-aaaa,subnet-bbbb
```

The stack creates: the ECS cluster, an Auto Scaling group of instances from your AMI (one `t3.medium` by default), a capacity provider, the task definition (host port 80 → container 8000, health check, CloudWatch logs in `/ecs/dapp-dashboard`) and the ECS service.

Find the address (the command is also in the stack outputs):

```bash
aws ec2 describe-instances --region us-west-2 \
  --filters Name=tag:Name,Values=dapp-dashboard-instance Name=instance-state-name,Values=running \
  --query 'Reservations[].Instances[].PublicIpAddress' --output text
```

Open `http://<that-ip>/`. Restrict who can reach it with `AllowedCidr=203.0.113.0/24` in the parameters.

**Updating:** rebuild the image, bake a new AMI, then re-run step 3 with the new `AmiId`. The Auto Scaling group replaces the instance.

**Removing:** `aws cloudformation delete-stack --stack-name dapp-dashboard --region us-west-2`, then deregister old AMIs in the EC2 console.

### The same AMI without ECS

To run one instance with no cluster, launch the AMI with this user data (and port 80 open):

```bash
#!/bin/bash
systemctl enable --now dapp-dashboard
```

### 3b. ECS Fargate (without an AMI)

If you prefer not to manage instances, `deploy/aws/ecs/deploy-ecs.sh` pushes the image to ECR and runs it on Fargate (1 vCPU, 2 GB) in the default VPC:

```bash
AWS_REGION=us-west-2 ./deploy/aws/ecs/deploy-ecs.sh
```

It creates what is missing (ECR repository, task execution role, cluster, security group on port 8000, service), waits for the service to settle and prints the public URL. Re-running it rolls out a new image. For a stable address or HTTPS, put an Application Load Balancer in front of the service, with its health check on `/api/health`.

---

## Rebuilding the data behind the dashboard

The site and the model API read pre-built files. After the pipeline or the model changes, from the repo root:

```bash
python demo/script/build_data.py       # demo/site/data.js            (questions, walks, compare, game)
python demo/script/build_signals.py    # demo/site/js/signals.js      (model weights per era)
python demo/script/build_more.py       # demo/site/data_more.js       (explore, model page, You vs the model)
                                       # dashboard/backend/model_data (model API)
```

`build_more.py` needs `model/tables/` from `python model/iterations.py --k 3 6` followed by `python model/final_model.py --k 3 6`. It checks that the two agree and stops with a message if they do not. Then rebuild the image.

## Checking a deployment

```bash
curl http://HOST/api/health                 # {"status":"ok","model_data":true}
curl http://HOST/api/model/summary          # scores, bands, two-stage policy
curl "http://HOST/api/model/predictions?test_year=2024&band=success"
curl http://HOST/api/model/forecast         # 2025 launches
curl "http://HOST/api/dapps?limit=5"        # data API over the curated dataset
```
