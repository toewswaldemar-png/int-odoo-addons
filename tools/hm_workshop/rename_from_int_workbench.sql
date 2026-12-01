-- Gives a database that has the module int_workbench the names of the module hm_workshop: the module, its external ids, the models, the
-- tables with their sequences, indexes, constraints and columns. Run it once, with the module hm_workshop in the addons path and before the
-- update of the module:
--
--   psql -d DATABASE -v ON_ERROR_STOP=1 -f tools/hm_workshop/rename_from_int_workbench.sql
--   odoo -d DATABASE -u hm_workshop --stop-after-init
--
-- Three models have another name than before: int.workbench.combo.template is hm.workshop.combo, its .level is hm.workshop.combo.level and
-- its .step is hm.workshop.combo.level.line. A database that has no int_workbench is left as it is (nothing matches).
BEGIN;

CREATE FUNCTION pg_temp.hm(t text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
    SELECT replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(t,
        'int_workbench_combo_template_step', 'hm_workshop_combo_level_line'),
        'int_workbench_combo_template_level', 'hm_workshop_combo_level'),
        'int_workbench_combo_template', 'hm_workshop_combo'),
        'int.workbench.combo.template.step', 'hm.workshop.combo.level.line'),
        'int.workbench.combo.template.level', 'hm.workshop.combo.level'),
        'int.workbench.combo.template', 'hm.workshop.combo'),
        'int_workbench', 'hm_workshop'),
        'int.workbench', 'hm.workshop'),
        'int-workbench', 'hm-workshop'),
        'IntWorkbench', 'HmWorkshop')
$$;

-- the module and what depends on it
UPDATE ir_module_module SET name = 'hm_workshop' WHERE name = 'int_workbench';
UPDATE ir_module_module_dependency SET name = 'hm_workshop' WHERE name = 'int_workbench';

-- external ids: the module, and the ids that the models of other modules made for fields of these models
UPDATE ir_model_data SET module = 'hm_workshop' WHERE module = 'int_workbench';
UPDATE ir_model_data SET name = pg_temp.hm(name) WHERE name LIKE '%int\_workbench%';

-- the models and what the framework keeps about their tables
UPDATE ir_model SET model = pg_temp.hm(model) WHERE model LIKE 'int.workbench.%';
UPDATE ir_model_fields SET
    model = pg_temp.hm(model),
    relation = pg_temp.hm(relation),
    relation_table = pg_temp.hm(relation_table),
    column1 = pg_temp.hm(column1),
    column2 = pg_temp.hm(column2)
WHERE model LIKE 'int.workbench.%' OR relation LIKE 'int.workbench.%' OR relation_table LIKE 'int\_workbench%'
    OR column1 LIKE 'int\_workbench%' OR column2 LIKE 'int\_workbench%';
UPDATE ir_model_relation SET name = pg_temp.hm(name) WHERE name LIKE 'int\_workbench%';
UPDATE ir_model_constraint SET name = pg_temp.hm(name) WHERE name LIKE 'int\_workbench%';

-- every other column that holds the name of a model as text (views, actions, attachments, messages, followers, filters, ...)
DO $$
DECLARE r record;
BEGIN
    FOR r IN
        SELECT table_name, column_name FROM information_schema.columns
        WHERE table_schema = 'public' AND data_type IN ('character varying', 'text')
          AND column_name IN ('model', 'res_model', 'model_name', 'binding_model', 'src_model', 'model_id')
          AND table_name NOT IN ('ir_model', 'ir_model_fields')
    LOOP
        EXECUTE format('UPDATE %I SET %I = pg_temp.hm(%I) WHERE %I LIKE %L', r.table_name, r.column_name, r.column_name, r.column_name, 'int.workbench.%');
    END LOOP;
END $$;

-- keys that begin with the name of the module
UPDATE ir_config_parameter SET key = pg_temp.hm(key) WHERE key LIKE 'int\_workbench.%';
UPDATE ir_ui_view SET key = pg_temp.hm(key) WHERE key LIKE 'int\_workbench.%';

-- the tables, then their sequences, indexes, constraints and the columns that were named after a table
DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT tablename AS name FROM pg_tables WHERE schemaname = 'public' AND tablename LIKE 'int\_workbench\_%' LOOP
        EXECUTE format('ALTER TABLE %I RENAME TO %I', r.name, pg_temp.hm(r.name));
    END LOOP;
    FOR r IN SELECT sequencename AS name FROM pg_sequences WHERE schemaname = 'public' AND sequencename LIKE 'int\_workbench\_%' LOOP
        EXECUTE format('ALTER SEQUENCE %I RENAME TO %I', r.name, pg_temp.hm(r.name));
    END LOOP;
    FOR r IN SELECT indexname AS name FROM pg_indexes WHERE schemaname = 'public' AND indexname LIKE 'int\_workbench\_%' LOOP
        -- the index of a constraint is renamed with the constraint
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = r.name) THEN
            EXECUTE format('ALTER INDEX %I RENAME TO %I', r.name, pg_temp.hm(r.name));
        END IF;
    END LOOP;
    FOR r IN
        SELECT c.conname AS name, t.relname AS tab FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace WHERE n.nspname = 'public' AND c.conname LIKE 'int\_workbench\_%'
    LOOP
        EXECUTE format('ALTER TABLE %I RENAME CONSTRAINT %I TO %I', r.tab, r.name, pg_temp.hm(r.name));
    END LOOP;
    FOR r IN SELECT table_name AS tab, column_name AS name FROM information_schema.columns WHERE table_schema = 'public' AND column_name LIKE 'int\_workbench\_%' LOOP
        EXECUTE format('ALTER TABLE %I RENAME COLUMN %I TO %I', r.tab, r.name, pg_temp.hm(r.name));
    END LOOP;
END $$;

-- the compiled assets name the old module in their paths: they are made again
DELETE FROM ir_attachment WHERE url LIKE '/web/assets/%';

COMMIT;
