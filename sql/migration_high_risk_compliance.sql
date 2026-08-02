-- Migration script to add EU AI Act High-Risk Compliance fields to gitstatdb

-- Add eu_high_risk_registry_id to repository table
ALTER TABLE repository ADD COLUMN eu_high_risk_registry_id VARCHAR(255) DEFAULT 'EU-HR-2026-0004279';
