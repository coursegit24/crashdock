# Deploy to AWS

This creates a VPC, load balancer, Fargate services and an RDS database. **It costs money while it runs.** Check the
AWS pricing calculator first. The template passes `cfn-lint` but has not been deployed yet, so test it before launch.

You need a domain, the AWS CLI signed in, Docker, and an ACM certificate for the domain in the same region.
Commands use Bash (Git Bash or WSL on Windows).

```bash
export AWS_REGION=us-east-1
REPO=$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$AWS_REGION.amazonaws.com
aws ecr create-repository --repository-name crashdock
aws ecr get-login-password | docker login --username AWS --password-stdin $REPO
docker build --platform linux/amd64 -t $REPO/crashdock:v1 . && docker push $REPO/crashdock:v1
aws cloudformation deploy --stack-name crashdock --template-file infra/aws.yaml --capabilities CAPABILITY_IAM \
  --parameter-overrides ImageUri=$REPO/crashdock:v1 CertificateArn=arn:aws:acm:...
aws cloudformation describe-stacks --stack-name crashdock --query "Stacks[0].Outputs"
```

Point your domain at the `Address` output. Tables are created on first start.

**Create an API key:** run a one-off task from the ECS console with the API task definition and the command
`crashdock,create-key,Owner name`, then read the key from its log. Delete that log stream afterwards.

**Remove it:** `aws cloudformation delete-stack --stack-name crashdock`. RDS keeps a final snapshot, which also costs
money until you delete it.

## Scaling

The API keeps no state, so Fargate adds copies when CPU passes 60 percent. Workers share the webhook queue safely.
Before heavy traffic, move to a larger database and add a rate limit at the edge.

## Cheaper option

The results page is static. GitHub Pages hosts it free with your own domain, using `.github/workflows/pages.yml`.
Start there, and add AWS when someone needs the hosted API.

## Carrier webhooks

Set `WebhookHosts` to the hosts allowed to receive events. Requests carry `X-Timestamp` and `X-Signature`, which is
HMAC SHA-256 over `timestamp.body`. Expect repeats and events out of order. That is part of the test.
