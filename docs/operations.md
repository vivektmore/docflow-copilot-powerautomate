# Operating the service

What the owner of a running deployment checks and does. Setting it up is in the
[README](../README.md#deploy-to-azure-optional). Commands use the names fixed in
`infra/main.tf`.

## Who does what

The owner approves each release, holds `infra/terraform.tfvars` and the
Terraform state, and receives the budget emails. Approvers
decide on documents above the limit, and someone checks the ones sent to manual review.

## Health

`GET /health` answers 200 when the app is up and its database responds, and 503 when the database
doesn't. The startup probe, Docker and the deploy workflow use it.

## What to look at

- **The workbench:** each document's status and the card it is waiting on.
- **Logs:** one JSON object per line. Each classification, completed form and approval writes its
  document ID, status, latency and cost, and no document content.
- **The `audit_log` and `approvals` tables:** what happened to each document and who decided.

Follow the app's logs live:

```sh
az containerapp logs show --name ca-docflow-copilot-powerautomate --resource-group rg-docflow-copilot-powerautomate \
  --container app --follow
```

Or list the last day's warnings and errors, in the Log Analytics workspace `log-docflow-copilot-powerautomate` (30 days are
kept):

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(1d) and ContainerAppName_s == "ca-docflow-copilot-powerautomate"
| extend entry = parse_json(Log_s)
| where tostring(entry.level) in ("WARNING", "ERROR")
| project TimeGenerated, level = tostring(entry.level), message = tostring(entry.message)
```

## Alerts

Both go to `budget_contact_emails`:

- **Failures:** every 15 minutes, Azure searches the last 30 minutes of logs for an AI provider failure or an error.
  It sends one email when it finds any, then another when they stop. Failures in between send no
  further emails.
- **Budget:** at 50% and 100% of the monthly amount.

To see what set off the failure alert, run its search:

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(1d) and ContainerAppName_s == "ca-docflow-copilot-powerautomate"
| where Log_s contains '"level": "ERROR"'
    or Log_s contains '"message": "provider_failed"'
| project TimeGenerated, Log_s
```

The alert reads the app's own log. It can't see an app that doesn't start, or requests that never
reach it.

## When something is wrong

| Sign | Likely cause | What to do |
|---|---|---|
| `/health` answers 503 | The database container is down or still starting | Read its log: the command above with `--container postgres` |
| The first request takes long | The app was asleep and is starting | Wait; it sleeps when idle to save cost |
| Data has disappeared | The app restarted or went to sleep | Expected, see "Limits to know" |
| `provider_failed` in the log | The model is down, over its limit, or the key is wrong | The documents are in manual review; check the key (below) |
| Power Automate gets 401 | The connector has an old API key | Update the connection with the current key |
| "This card is out of date" | The document changed, or the database was reset | Use the newest card |

## Rolling back

Every release has an image tagged with its commit. Point the app at the last good one:

```sh
az containerapp update --name ca-docflow-copilot-powerautomate --resource-group rg-docflow-copilot-powerautomate \
  --container-name app --image ghcr.io/<github-owner>/docflow-copilot-powerautomate:sha-<first 7 characters of the commit>
```

This starts a new replica with an empty database, which the older image sets up itself, so there
are no migrations to undo. Save any data you need first.

## Changing keys

A running app keeps its old secrets until it is restarted. After any change below:

```sh
az containerapp revision list --name ca-docflow-copilot-powerautomate --resource-group rg-docflow-copilot-powerautomate \
  --query "[].name" --output tsv
az containerapp revision restart --name ca-docflow-copilot-powerautomate --resource-group rg-docflow-copilot-powerautomate \
  --revision <name>
```

A restart also empties the database.

| Key | How |
|---|---|
| Connector API key | Run `terraform -chdir=infra apply -replace=random_password.connector_key`, then restart. Read the new key with `terraform -chdir=infra output -raw connector_api_key`. Update the Power Automate connection too. |
| Azure AI Foundry | Regenerate the key on the resource, set `azure_foundry_api_key`, apply, restart. |
| Database passwords | `terraform -chdir=infra apply -replace=random_password.db_admin` `-replace=random_password.db_app`, then restart: the new, empty database is created with the new password. |

GitHub signs in to Azure without a stored password, so there is no deployment key to change.

## Limits to know

- **The database is temporary.** Postgres runs beside the app, and its data is lost at every
  restart, release and idle spell. Move to Azure Database for PostgreSQL before keeping data that
  matters: it also brings automatic backups, which this setup doesn't have.
- **One replica.** A second one would have its own, separate database. How much load one replica
  takes has not been tested.
- **Filing goes to a simulated SharePoint** until a Microsoft 365 tenant is connected.
