# Data platform monorepo

| Folder | What | Deployed by |
| --- | --- | --- |
| `cloud/` | Terraform project. Added when a cloud provider (currently AWS) is connected | `.github/workflows/cloud.yml` |
| [`warehouse/`](warehouse) | dbt project (Snowflake models) | `.github/workflows/warehouse.yml` |

Pull requests run checks (`terraform plan`, `dbt debug`). Merging to `main` deploys.

The `.github/workflows` are added by the final setup step, after GitHub, AWS and Snowflake are connected.

## Repository configuration

Set when AWS is connected (and refreshed whenever it is reconnected), used by cloud:

| Kind | Name | Used by |
| --- | --- | --- |
| Secret | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | cloud |
| Variable | `AWS_REGION`, `TF_STATE_BUCKET` | cloud |

Set when Snowflake is connected (and refreshed whenever it is reconnected), used by warehouse:

| Kind | Name |
| --- | --- |
| Secret | `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PRIVATE_KEY`, `SNOWFLAKE_ROLE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_SCHEMA` |
