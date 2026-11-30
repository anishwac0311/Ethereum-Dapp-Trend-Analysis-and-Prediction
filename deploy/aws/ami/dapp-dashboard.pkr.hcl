# Packer template: bakes an AMI that runs the DApp dashboard.
#
# Base: the Amazon ECS-optimized Amazon Linux 2023 AMI, so the same image works two ways:
#   1. as the container-instance AMI of an ECS cluster (deploy/aws/ami/ecs-cluster.yml), the preferred path;
#      the dashboard image is pre-loaded and ECS is told to prefer the cached copy, so tasks start
#      without pulling from a registry;
#   2. standalone on one EC2 instance: user data `systemctl enable --now dapp-dashboard` (see DEPLOY.md).
#
# Build (from the repo root, with AWS credentials and Docker available):
#   docker build -t dapp-dashboard:latest .
#   docker save dapp-dashboard:latest | gzip > deploy/aws/ami/dapp-dashboard.tar.gz
#   packer init deploy/aws/ami && packer build -var region=us-west-2 deploy/aws/ami/dapp-dashboard.pkr.hcl

packer {
  required_plugins {
    amazon = {
      source  = "github.com/hashicorp/amazon"
      version = ">= 1.3.0"
    }
  }
}

variable "region" {
  type    = string
  default = "us-west-2"
}

variable "instance_type" {
  type    = string
  default = "t3.medium"
}

variable "image_tar" {
  type        = string
  default     = "deploy/aws/ami/dapp-dashboard.tar.gz"
  description = "Output of: docker save dapp-dashboard:latest | gzip"
}

locals {
  stamp = formatdate("YYYYMMDD-hhmm", timestamp())
}

source "amazon-ebs" "dashboard" {
  region        = var.region
  instance_type = var.instance_type
  ssh_username  = "ec2-user"
  ami_name      = "dapp-dashboard-ecs-${local.stamp}"
  ami_description = "Ethereum DApp dashboard (site + APIs + curated dataset) on the ECS-optimized Amazon Linux 2023 AMI"

  source_ami_filter {
    filters = {
      name                = "al2023-ami-ecs-hvm-*-x86_64"
      virtualization-type = "hvm"
      root-device-type    = "ebs"
    }
    owners      = ["amazon"]
    most_recent = true
  }

  launch_block_device_mappings {
    device_name           = "/dev/xvda"
    volume_size           = 30
    volume_type           = "gp3"
    delete_on_termination = true
  }

  tags = {
    Name    = "dapp-dashboard"
    Project = "ethereum-dapp-trends"
    Built   = local.stamp
  }
}

build {
  sources = ["source.amazon-ebs.dashboard"]

  provisioner "file" {
    source      = var.image_tar
    destination = "/tmp/dapp-dashboard.tar.gz"
  }

  provisioner "file" {
    source      = "deploy/aws/ami/dapp-dashboard.service"
    destination = "/tmp/dapp-dashboard.service"
  }

  provisioner "shell" {
    inline = [
      "set -eux",
      "sudo systemctl start docker",
      "gunzip -c /tmp/dapp-dashboard.tar.gz | sudo docker load",
      "rm /tmp/dapp-dashboard.tar.gz",
      "sudo docker image ls dapp-dashboard",
      # ECS: use the image baked into the AMI instead of pulling it
      "echo 'ECS_IMAGE_PULL_BEHAVIOR=prefer-cached' | sudo tee -a /etc/ecs/ecs.config",
      "echo 'ECS_DISABLE_IMAGE_CLEANUP=true' | sudo tee -a /etc/ecs/ecs.config",
      # standalone: a unit that runs the container on port 80, off until enabled by user data
      "sudo mv /tmp/dapp-dashboard.service /etc/systemd/system/dapp-dashboard.service",
      "sudo systemctl daemon-reload"
    ]
  }
}
