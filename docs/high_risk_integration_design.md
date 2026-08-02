# High-Risk AI Compliance Architecture: GitStatsDB + NAO

**Status:** Approved Design  
**Context:** The integration of GitStatsDB with NAO (or any downstream AI analysis tool querying the database) for developer productivity tracking classifies the system as a **High-Risk AI System** under Annex III (HR/Employment) of the EU AI Act.

This document outlines the compliance design for **Providers** and provides a tailored compliance guide for **Deployers in a Startup/Small Organization** (where formal union structures do not exist, but regulatory transparency and oversight are still required).

---

## 1. The Core Compliance Challenge

When GitStatsDB feeds developer metadata (commits, cycle times, rework rates) into a data warehouse where an AI tool (NAO) queries it:
1.  **Lack of System-level Control:** Because NAO directly queries the database or data warehouse, GitStatsDB cannot programmatically intercept or block managers from asking NAO questions like *"Who is the least productive developer?"* or *"Who should we lay off?"*
2.  **Tracking Risk:** If direct identifiers (names/emails) exist in the database, the AI tool can easily evaluate specific employees, violating Article 14 (Human Oversight) and Article 26 (Deployer obligations) unless strict safeguards are in place.

---

## 2. Recommended Compliance Architecture

To address this challenge, we implement a three-layered compliance strategy:

```
┌─────────────────────────────────────────────────────────┐
│ 1. Data Pipeline Layer (GitStatsDB)                     │
│    - Mandatory Pseudonymization (--anonymize)           │
│    - Secure Salt Management                             │
├─────────────────────────────────────────────────────────┤
│ 2. Data Warehouse Layer (MySQL/Security)                │
│    - Strict Access Control                              │
│    - Auditable DB Views                                 │
├─────────────────────────────────────────────────────────┤
│ 3. Organizational Policy Layer (Employer/Deployer)      │
│    - Works Council approval                             │
│    - Mandatory Human Audit before HR action             │
└─────────────────────────────────────────────────────────┘
```

### Layer 1: Data Pipeline Sanitization (GitStatsDB)
*   **Enforce `--anonymize` as Default:** In production environments connected to downstream AI tools, GitStatsDB must be run with the `--anonymize` flag active.
*   **Decoupled Salt Access:** The hashing salt (`GITSTATDB_SALT`) must be kept in a highly secure secret store (e.g., Vault, AWS Secrets Manager) and **never** exposed to the database users or BI/AI tool connections.
*   **Result:** Downstream AI tools only see pseudonyms (e.g., `dev_c3f81e8b`). While the AI can evaluate *team productivity patterns*, it cannot trace scores to individuals without authorization.

### Layer 2: Database Access Controls (MySQL)
*   **Least Privilege Access:** Grant the AI tool read-only permissions to the database.
*   **Restricted Views:** Expose a database View that does not contain direct identifiers.
*   **Audit Logging:** Enable database query logging to track what queries the AI tool is executing against the schemas.

### Layer 3: Organizational Policy (Deployer/Employer Compliance)
Under Article 26 of the EU AI Act, the organization deploying the AI system must implement the following non-technical safeguards:
*   **Works Council Consultation:** Formally present the NAO integration to employee representatives (unions/works councils) and obtain operational clearance.
*   **The "No Automated Decisions" Rule:** Establish a binding HR policy dictating that AI-generated scores or metrics from NAO cannot be used as the sole basis for:
    *   Hiring or firing decisions.
    *   Performance ratings or promotions.
    *   Salary adjustments or bonuses.
*   **Mandatory Human Audit:** Any action regarding an employee's performance must undergo a complete, independent human review (a manager verifying the developer's actual contributions, commits, and context manually).
*   **Employee Disclosure:** Provide written notice to employees describing what data is being collected and how the AI tool analyzes it.

---

## 3. Provider Compliance Specifications

### Human Oversight Controls (Article 14)
There are no specific human oversight controls possible to implement in GitStatsDB since NAO queries the datawarehouse directly.

### Technical Documentation & Instructions (Articles 11 & 13)
To ensure compliance with system transparency:
*   **Version-Controlled Docs:** All "Instructions for Use" (detailing model parameters, instructions on how supervisors should interpret scores, and known limitations) and the "Annex IV Technical Pack" are distributed directly in the `docs/` folder of the GitStatsDB repository.
*   **Manager Guidance:** The documentation must contain explicit guidelines prohibiting the use of scores for direct HR penalties without human verification.

### Automated Logging (Article 12)
To provide operational traceability and tamper-resistant audit logs:
*   **Audit Database Table:** A MySQL table `gitstatdb_audit_log` records high-level operational events:
    *   ETL executions (timestamp, repository, commit ranges, execution flags).
    *   Anonymization execution audits (confirming whether `--anonymize` was active and salt validation).
    *   Downstream access telemetry.
*   **System File Log:** Detailed debug traces and NAO API request/response logs are written to `log/gitstatdb{YYYY}{MM}{DD}.log` in JSON format, configured to be forwarded to centralized log management systems (e.g., Datadog, ELK) to prevent tampering and guarantee the 6-month regulatory retention.

### Registration & CE Marking (Articles 51 & 49)
To declare compliance and conformity:
*   **CLI Declaration:** The command-line startup output prints the CE compliance mark, EU registry ID, and a warning that the tool is subject to the EU AI Act when run in worker evaluation contexts.
*   **Database Metadata:** The `repository` table metadata fields are populated with the EU High-Risk Registry identifier, allowing BI dashboards (e.g., Metabase, Superset) to display the CE compliance watermark on metrics pages.
*   **Licenses & README:** The repository `README.md` and licensing documentation declare the high-risk classification and link to the registry database record.

---

## 4. Deployer Compliance Specifications: Startup/Small Organization Guide

For startups or small businesses where formal employee representation (like works councils or trade unions) does not exist, the organization must implement alternative compliance steps to fulfill Article 26:

### Developer Notification & Transparency
Since there is no union to consult, transparency is managed directly with employees:
1.  **Employee Privacy Notice Update:** Incorporate the GitStatsDB + NAO evaluation details into the company's privacy policy. The notice must specify what metrics are tracked (e.g., cycle times, rework rates) and the scope of the AI's evaluations.
2.  **Team Announcement:** Send an internal email/onboarding briefing to the engineering team announcing the integration and its goals (e.g., pipeline optimization, not individual penalization).
3.  **Wiki FAQ:** Maintain a transparent "Metrics FAQ" document in the company wiki explaining how the calculations work.

### Human Oversight & Joint Supervision
*   **Joint Overseers:** Designate both the **CTO/Engineering Leads** and the **HR Representative** as joint human overseers of the AI evaluations.
*   **Cross-Referencing Rule:** Any decision involving a developer's performance review, compensation change, or role change must be manually verified and signed off by both Engineering and HR leads. Neither department can act on AI scores independently.

### Log Retention (MySQL Table Cleanup)
*   **SQL-level Retention:** Audit logs and tool activity logs are stored directly inside the MySQL database (`gitstatdb_audit_log` table).
*   **Automated Pruning:** Run an automated SQL script (via cron or database events) every 24 hours to delete any log records older than 180 days (6 months) to fulfill the retention mandate while avoiding storage bloat.
    ```sql
    DELETE FROM gitstatdb_audit_log WHERE event_timestamp < DATE_SUB(NOW(), INTERVAL 180 DAY);
    ```

---

## 5. High-Risk Compliance Responsibility Matrix

| Obligation | Implementation Action | Responsible Party |
| :--- | :--- | :--- |
| **Data Protection** | Run GitStatsDB with `--anonymize` and isolate the salt | System Administrator |
| **Transparency Notice** | Update Privacy Notice and send internal team briefing | HR / Legal Team |
| **Oversight Audit** | Joint sign-off by Engineering Leads and HR on reviews | Engineering & HR Leads |
| **Execution Logging** | Setup `gitstatdb_audit_log` table with 180-day cleanup event | Database Admin |
| **Registry & CE Marking** | Maintain CLI printing, repository metadata columns, and README | System Provider |
