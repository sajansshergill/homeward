-- Unity Catalog permissions by role.
-- Groups are expected to exist in the account: homeward_engineers,
-- homeward_finance, homeward_analysts and homeward_auditors.

-- Data engineers run the pipelines and own every layer.
GRANT USE CATALOG ON CATALOG ${catalog} TO `homeward_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE, CREATE VOLUME, READ VOLUME, WRITE VOLUME
  ON SCHEMA ${catalog}.landing TO `homeward_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.bronze TO `homeward_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.silver TO `homeward_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.gold TO `homeward_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.recon TO `homeward_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.ops TO `homeward_engineers`;

-- The extractor service principal only writes to the landing volume.
GRANT USE CATALOG ON CATALOG ${catalog} TO `homeward-extractor`;
GRANT USE SCHEMA, READ VOLUME, WRITE VOLUME ON SCHEMA ${catalog}.landing TO `homeward-extractor`;

-- Finance reviews reconciliation and approves sign-off.
GRANT USE CATALOG ON CATALOG ${catalog} TO `homeward_finance`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.recon TO `homeward_finance`;
GRANT MODIFY ON TABLE ${catalog}.recon.migration_signoff TO `homeward_finance`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.gold TO `homeward_finance`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.silver TO `homeward_finance`;

-- Analysts and BI tools read the gold layer only.
GRANT USE CATALOG ON CATALOG ${catalog} TO `homeward_analysts`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.gold TO `homeward_analysts`;

-- Auditors can read everything and change nothing.
GRANT USE CATALOG ON CATALOG ${catalog} TO `homeward_auditors`;
GRANT USE SCHEMA, SELECT, READ VOLUME ON SCHEMA ${catalog}.landing TO `homeward_auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.bronze TO `homeward_auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.silver TO `homeward_auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.gold TO `homeward_auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.recon TO `homeward_auditors`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.ops TO `homeward_auditors`;

-- Raw legacy data can contain personal information; keep bronze away from analysts.
REVOKE SELECT ON SCHEMA ${catalog}.bronze FROM `homeward_analysts`;
