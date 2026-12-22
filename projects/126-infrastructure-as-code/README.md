# Infrastructure as Code (Terraform)

A reusable, tested Terraform codebase that provisions a classic three-tier
web application on AWS: a **VPC** with public / private / database subnets, an
auto-scaled **compute** tier behind a load balancer, and a managed **database**.
The same modules are composed into a cheap `dev` environment and a highly
available `prod` environment, differing only in their `terraform.tfvars`.

All 38 tests run **offline with a mocked AWS provider**: no AWS account, no
credentials and no cost to run them.

```
                     internet
                        │ :80
              ┌─────────▼──────────┐
  public      │  Application LB    │   NAT GW (1 or per-AZ)
  10.x.0/20…  └─────────┬──────────┘
                        │ :8080 (SG → SG only)
              ┌─────────▼──────────┐
  private     │ Auto Scaling group │──► egress via NAT
              └─────────┬──────────┘
                        │ :5432 (app SG only)
              ┌─────────▼──────────┐
  database    │  RDS (Postgres)    │   no route to the internet at all
              └────────────────────┘
```

## Layout

```
126-infrastructure-as-code/
├── modules/
│   ├── vpc/        # subnets computed with cidrsubnet(), IGW, NAT modes, route tables, flow logs
│   ├── compute/    # ALB, target group, launch template (IMDSv2), ASG, CPU target tracking
│   └── database/   # RDS, subnet group, SG, TLS-enforcing parameter group, managed secret
├── environments/
│   ├── dev/        # 2 AZs, single NAT, 1 small instance, no Multi-AZ DB
│   └── prod/       # 3 AZs, NAT per AZ, flow logs, 2-6 instances, Multi-AZ protected DB
└── Makefile        # fmt-check, validate, test across every directory
```

Each module has `variables.tf`, `main.tf`, `outputs.tf`, `versions.tf` and a
`tests/*.tftest.hcl` suite.

## Key concepts demonstrated

| Concept | Where |
|---|---|
| **Declarative infrastructure & dependency graphs.** Resources reference each other (`aws_subnet.public[i].id`) and Terraform derives the creation order. | everywhere |
| **Module composition.** Small single-purpose modules with typed inputs and outputs, wired together by root modules. | `environments/*/main.tf` |
| **CIDR arithmetic.** The VPC block is split into `2^newbits` equal slots with `cidrsubnet()`; each tier takes a contiguous run, so subnets can never overlap. | `modules/vpc/main.tf` |
| **`count`/conditional resources.** NAT gateways and route tables scale between 0, 1 or N from one enum input. | `nat_gateway_mode` |
| **Validation, preconditions and fail-fast design.** Bad input is rejected at plan time with a readable message, e.g. not enough subnet slots, `min <= desired <= max`, Multi-AZ without backups. | `validation` / `precondition` blocks |
| **Least-privilege networking.** Security groups trust other security groups, not CIDRs, and the database subnets have no default route. | compute & database modules |
| **Secrets hygiene.** `manage_master_user_password = true` makes RDS generate and rotate the password in Secrets Manager, so it never appears in code or state. | `modules/database` |
| **Hardening defaults.** IMDSv2 required, encrypted EBS and RDS storage, TLS forced via parameter group, default SG locked down, ALB drops invalid headers. | — |
| **Environment promotion.** The same code is used for dev and prod, with only the variables changing. | `environments/*/terraform.tfvars` |
| **Infrastructure unit testing.** `terraform test` with `mock_provider`, `override_resource` and `expect_failures`. | `*/tests/` |

### Subnet math example

With `cidr_block = "10.0.0.0/16"`, 3 AZs and `subnet_newbits = 4` there are
16 `/20` slots (4,091 usable IPs each):

| Slot | Tier | CIDR |
|---|---|---|
| 0-2 | public | 10.0.0.0/20, 10.0.16.0/20, 10.0.32.0/20 |
| 3-5 | private | 10.0.48.0/20, 10.0.64.0/20, 10.0.80.0/20 |
| 6-8 | database | 10.0.96.0/20, 10.0.112.0/20, 10.0.128.0/20 |
| 9-15 | free for future tiers | |

## Requirements

* [Terraform](https://developer.hashicorp.com/terraform/install) **>= 1.7** *or* [OpenTofu](https://opentofu.org) **>= 1.8**.
  The tests use `mock_provider`, which needs those versions.
* The `hashicorp/aws` provider, v5.x, downloaded automatically by `init`.
* AWS credentials only if you want to run a real `plan`/`apply`.

## Build, validate & test

```bash
make all                 # fmt-check + validate + test in every module/env
make test                # just the tests
make test TF=terraform   # force Terraform instead of OpenTofu
```

Or run a single suite by hand:

```bash
cd modules/vpc
terraform init -backend=false
terraform test
```

Example output (these suites were built and run with OpenTofu 1.8.5 and AWS provider 5.80.0):

```
==> test modules/vpc
tests/vpc.tftest.hcl... pass
  run "computes_non_overlapping_subnet_cidrs"... pass
  run "one_subnet_per_tier_per_az"... pass
  run "single_nat_is_default"... pass
  run "per_az_nat_keeps_traffic_in_zone"... pass
  run "no_nat_means_isolated_private_tier"... pass
  run "public_tier_routes_to_internet_gateway"... pass
  run "flow_logs_are_optional"... pass
  run "small_vpc_with_one_az"... pass
  run "rejects_bad_cidr"... pass
  run "rejects_unknown_nat_mode"... pass
  run "rejects_duplicate_azs"... pass
  run "rejects_too_many_azs_for_slot_count"... pass
Success! 12 passed, 0 failed.
==> test modules/compute       Success! 10 passed, 0 failed.
==> test modules/database      Success! 11 passed, 0 failed.
==> test environments/dev      Success! 2 passed, 0 failed.
==> test environments/prod     Success! 3 passed, 0 failed.
```

> **Note on mocks:** the AWS provider still validates attribute *formats*
> (for example, a launch template ID must start with `lt-`), so the test files
> give mocked resources realistic-looking IDs and ARNs.

## Deploying for real (your own AWS account)

> ⚠️ This creates billable resources (NAT gateways, an ALB and RDS cost money
> by the hour). Use a sandbox account and `destroy` when you are done.

```bash
cd environments/dev
# optional: uncomment the S3 backend in versions.tf first
terraform init
terraform plan -out=dev.tfplan
terraform apply dev.tfplan
terraform output url          # http://csapp-dev-alb-....elb.amazonaws.com
terraform destroy
```

The DB password is never printed. Retrieve it from Secrets Manager using the
`database_secret_arn` output.

## Using a module elsewhere

```hcl
module "network" {
  source           = "./modules/vpc"
  name             = "analytics"
  cidr_block       = "172.16.0.0/16"
  azs              = ["eu-west-1a", "eu-west-1b"]
  nat_gateway_mode = "none"   # fully private, e.g. for batch jobs using VPC endpoints
}
```

## Possible extensions

* HTTPS: ACM certificate plus a 443 listener, and redirect 80 to 443.
* VPC endpoints (S3, ECR, SSM) so private subnets work with `nat_gateway_mode = "none"`.
* Replace the ASG with ECS Fargate or EKS.
* Add a `staging` environment, or use Terragrunt / workspaces to remove the duplicated root files.
* Policy-as-code checks with `tflint`, `checkov` or OPA/Conftest in CI.
* A GitHub Actions workflow that runs `make all` on every PR and posts `plan` output.
* Read replicas and Performance Insights for the database module.
