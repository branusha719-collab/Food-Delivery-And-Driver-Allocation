# Running Foodgy on AWS

| Piece | What it does |
|---|---|
| EC2 `t3.small` | Runs all containers. No SSH; use Session Manager. |
| Caddy | HTTPS with a free certificate, on an `sslip.io` name |
| Parameter Store | Secrets, under `/foodgy/` |
| S3 and Lambda | A snapshot arriving in `raw/` starts the Lambda that checks and cleans it into `processed/` |
| CloudWatch | Logs (`/foodgy/app`), the `foodgy` dashboard, and alarms by email |

**Create it.** Put `MONGO_PASSWORD`, `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` in Parameter Store as SecureStrings under `/foodgy/`
(optionally `GEMINI_API_KEY`, and `GENAI_PROVIDER` = `gemini`), then create a stack from `template.yaml`.
The Lambda stack is in `data-engineering/lambdas/`; on this server, leave its `MongoUrl` empty.

**Update it.** In a Session Manager terminal: `sudo foodgy-deploy ai-ml` (or another branch).

**Nightly snapshot.** `deploy/aws/nightly-snapshot.sh`, started by `/etc/cron.d/foodgy` at 02:00 India time.

**Remove it.** Empty the S3 bucket, then delete the `foodgy` and `foodgy-data` stacks.
