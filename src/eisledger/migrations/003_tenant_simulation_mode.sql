-- NULL marks legacy tenants awaiting initialization from operator configuration.
ALTER TABLE tenants ADD COLUMN simulation_mode INTEGER CHECK (simulation_mode IN (0,1));
CREATE TRIGGER tenant_simulation_mode_immutable
BEFORE UPDATE OF simulation_mode ON tenants
WHEN OLD.simulation_mode IS NOT NULL AND NEW.simulation_mode IS NOT OLD.simulation_mode
BEGIN
    SELECT RAISE(ABORT, 'Tenant simulation mode is immutable');
END;
