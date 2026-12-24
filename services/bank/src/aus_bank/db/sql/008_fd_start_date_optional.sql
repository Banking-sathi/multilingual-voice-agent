-- The dummy-data workbook AU Bank provided has no booking date for a fixed deposit, so the
-- column we added for it becomes optional (decision 94). With no booking date the service
-- reports the deposit's value, rate and maturity date and makes no maturity estimate.
ALTER TABLE bank.fixed_deposits ALTER COLUMN start_date DROP NOT NULL;
