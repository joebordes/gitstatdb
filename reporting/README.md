# GitStatDB External Reporting Tools

This directory contains resources to connect **GitStatDB** with external reporting and Business Intelligence tools.

> **⚠️ COMMERCIAL / ON-DEMAND FEATURES**
>
> The advanced reporting templates, dashboard configurations, and setup scripts available in this directory are provided as **On-Demand Services**.
>
> While the core GitStatDB database extractor is open source, the pre-configured dashboards for Metabase, Superset, and other tools are premium features. **If you are interested in accessing these reporting suites, please contact the author to arrange payment and delivery.**

---

## Metabase

Once you have acquired the premium Metabase pack, follow these instructions to visualize your Git statistics:

1.  **Prepare the Database**:
    *   Create a new MySQL database for Metabase data.
    *   Load the provided dump file into it:
        ```bash
        mysql -u root -p new_metabase_db < reporting/metabase/gitstatsmb.sql
        ```

2.  **Configure Access**:
    *   Create a non-root MySQL user specifically to run Metabase and access the database.

3.  **Update Connection Details**:
    *   You must update the connection settings to point to your specific `gitstatdb` data.
    *   Edit the Metabase database directly (using tools like phpMyAdmin or Adminer).
    *   Locate the **`metabase_database`** table.
    *   Find the row labeled **"GIT Statistics"**.
    *   Update the `details` column (or host/user/password fields) to match the credentials `gitstatdb` uses to connect to your repository data.

4.  **Install and Run**:
    *   Download the Metabase `.jar` file and place it into the `reporting/metabase/` directory.
    *   Edit the `runmb.sh` script to adapt environment variables to your system if necessary.
    *   Start Metabase:
        ```bash
        ./runmb.sh
        ```

## Superset

*Status: Experimental / On-Demand*

Work on Superset integration is available upon request. Most of the complex SQL logic (such as author aggregation and churn stats) is already handled at the database level, making migration from Metabase to Superset straightforward if required.

## Custom Reports & Others

If you require integration with other BI tools (Tableau, PowerBI, Grafana) or need specific custom SQL reports (e.g., "Authors of the Month" or specific churn metrics), these services are available on an on-demand basis.

**Contact the author for a quote.**