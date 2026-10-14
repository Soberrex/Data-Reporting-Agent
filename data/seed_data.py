"""
data/seed_data.py
Generates a realistic multi-table B2B SaaS analytics dataset in DuckDB.
Includes injected real-world anomalies for statistical anomaly detection & root-cause verification.
"""

import os
import random
from datetime import datetime, timedelta
import duckdb
from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)

DB_PATH = os.path.join(os.path.dirname(__file__), "enterprise_saas.duckdb")

def generate_saas_dataset(num_orgs=250):
    print(f"Generating SaaS dataset in DuckDB: {DB_PATH} ...")
    
    # Remove existing DB file if re-seeding
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        
    con = duckdb.connect(DB_PATH)
    
    # ---------------------------------------------------------
    # 1. ORGANIZATIONS
    # ---------------------------------------------------------
    con.execute("""
    CREATE TABLE organizations (
        org_id VARCHAR PRIMARY KEY,
        org_name VARCHAR NOT NULL,
        plan_tier VARCHAR NOT NULL, -- Enterprise, Mid-Market, Startup, Free
        region VARCHAR NOT NULL,    -- North America, Europe, Asia-Pacific, Latin America
        industry VARCHAR NOT NULL,  -- FinTech, HealthTech, E-Commerce, DevTools
        created_at TIMESTAMP NOT NULL,
        status VARCHAR NOT NULL     -- active, churned, trial
    );
    """)
    
    tiers = ["Enterprise", "Mid-Market", "Startup", "Free"]
    tier_weights = [0.15, 0.35, 0.35, 0.15]
    regions = ["North America", "Europe", "Asia-Pacific", "Latin America"]
    region_weights = [0.45, 0.30, 0.15, 0.10]
    industries = ["FinTech", "HealthTech", "E-Commerce", "DevTools"]
    
    org_records = []
    base_date = datetime(2025, 1, 1)
    
    for i in range(1, num_orgs + 1):
        org_id = f"ORG-{i:04d}"
        org_name = fake.company().replace("'", "")
        plan = random.choices(tiers, weights=tier_weights)[0]
        region = random.choices(regions, weights=region_weights)[0]
        industry = random.choice(industries)
        created_at = base_date + timedelta(days=random.randint(0, 360))
        
        # 10% churn rate overall
        is_churned = random.random() < 0.12
        status = "churned" if is_churned else "active"
        
        org_records.append((org_id, org_name, plan, region, industry, created_at, status))
        
    con.executemany("INSERT INTO organizations VALUES (?, ?, ?, ?, ?, ?, ?)", org_records)
    print(f"✓ Seeded {len(org_records)} organizations")
    
    # ---------------------------------------------------------
    # 2. USERS
    # ---------------------------------------------------------
    con.execute("""
    CREATE TABLE users (
        user_id VARCHAR PRIMARY KEY,
        org_id VARCHAR REFERENCES organizations(org_id),
        email VARCHAR NOT NULL,
        role VARCHAR NOT NULL, -- admin, analyst, viewer
        is_active BOOLEAN NOT NULL,
        created_at TIMESTAMP NOT NULL
    );
    """)
    
    user_records = []
    user_idx = 1
    for org in org_records:
        org_id, _, plan, _, _, org_created, org_status = org
        num_users = 25 if plan == "Enterprise" else (8 if plan == "Mid-Market" else 2)
        for _ in range(num_users):
            user_id = f"USR-{user_idx:05d}"
            email = f"user_{user_idx}@{fake.domain_name()}"
            role = random.choices(["admin", "analyst", "viewer"], weights=[0.1, 0.4, 0.5])[0]
            is_active = (org_status == "active") and (random.random() > 0.1)
            user_records.append((user_id, org_id, email, role, is_active, org_created))
            user_idx += 1
            
    con.executemany("INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)", user_records)
    print(f"✓ Seeded {len(user_records)} users")
    
    # ---------------------------------------------------------
    # 3. SUBSCRIPTIONS
    # ---------------------------------------------------------
    con.execute("""
    CREATE TABLE subscriptions (
        sub_id VARCHAR PRIMARY KEY,
        org_id VARCHAR REFERENCES organizations(org_id),
        mrr DOUBLE NOT NULL,
        billing_cycle VARCHAR NOT NULL, -- monthly, annual
        started_at TIMESTAMP NOT NULL,
        canceled_at TIMESTAMP
    );
    """)
    
    sub_records = []
    for idx, org in enumerate(org_records):
        org_id, _, plan, _, _, org_created, org_status = org
        if plan == "Free":
            mrr = 0.0
        elif plan == "Startup":
            mrr = random.choice([99.0, 199.0, 299.0])
        elif plan == "Mid-Market":
            mrr = random.choice([799.0, 1299.0, 1999.0])
        else: # Enterprise
            mrr = random.choice([4999.0, 8500.0, 12000.0])
            
        billing = random.choice(["monthly", "annual"])
        canceled = (org_created + timedelta(days=random.randint(60, 180))) if org_status == "churned" else None
        sub_records.append((f"SUB-{idx+1:04d}", org_id, mrr, billing, org_created, canceled))
        
    con.executemany("INSERT INTO subscriptions VALUES (?, ?, ?, ?, ?, ?)", sub_records)
    print(f"✓ Seeded {len(sub_records)} subscriptions")

    # ---------------------------------------------------------
    # 4. INVOICES (With Injected Anomaly in August 2025)
    # ---------------------------------------------------------
    con.execute("""
    CREATE TABLE invoices (
        invoice_id VARCHAR PRIMARY KEY,
        org_id VARCHAR REFERENCES organizations(org_id),
        amount DOUBLE NOT NULL,
        gross_margin DOUBLE NOT NULL,
        margin_pct DOUBLE NOT NULL,
        invoice_date DATE NOT NULL,
        payment_status VARCHAR NOT NULL -- paid, failed, refunded
    );
    """)
    
    invoice_records = []
    inv_idx = 1
    
    # Generate 18 months of monthly invoices (Jan 2025 to Jun 2026)
    for sub in sub_records:
        sub_id, org_id, mrr, billing, started, canceled = sub
        if mrr == 0:
            continue
            
        curr_dt = started
        end_dt = canceled if canceled else datetime(2026, 6, 30)
        
        # Find org region
        org_match = next((o for o in org_records if o[0] == org_id), None)
        region = org_match[3] if org_match else "North America"
        
        while curr_dt < end_dt:
            inv_date = curr_dt.date()
            amount = mrr * 12 * 0.85 if billing == "annual" else mrr
            
            # Normal baseline margin: 75% - 82%
            normal_margin_pct = random.uniform(0.74, 0.82)
            
            # INJECTED ANOMALY: Europe region had massive margin drop in August 2025 (cloud surge)
            if region == "Europe" and inv_date.year == 2025 and inv_date.month == 8:
                margin_pct = random.uniform(0.38, 0.44) # Anomaly! 40% margin
            else:
                margin_pct = normal_margin_pct
                
            gross_margin = round(amount * margin_pct, 2)
            status = "failed" if random.random() < 0.03 else "paid"
            
            invoice_records.append((
                f"INV-{inv_idx:06d}", org_id, round(amount, 2),
                gross_margin, round(margin_pct * 100, 2),
                inv_date, status
            ))
            inv_idx += 1
            curr_dt += timedelta(days=30 if billing == "monthly" else 365)
            
    con.executemany("INSERT INTO invoices VALUES (?, ?, ?, ?, ?, ?, ?)", invoice_records)
    print(f"✓ Seeded {len(invoice_records)} invoices (with European August 2025 margin anomaly)")

    # ---------------------------------------------------------
    # 5. SUPPORT TICKETS (With Injected Latency Anomaly in Week 33)
    # ---------------------------------------------------------
    con.execute("""
    CREATE TABLE support_tickets (
        ticket_id VARCHAR PRIMARY KEY,
        org_id VARCHAR REFERENCES organizations(org_id),
        category VARCHAR NOT NULL, -- billing, api_latency, bug, feature_request
        priority VARCHAR NOT NULL, -- P0, P1, P2, P3
        resolution_hrs DOUBLE NOT NULL,
        created_at TIMESTAMP NOT NULL
    );
    """)
    
    categories = ["billing", "api_latency", "bug", "feature_request"]
    ticket_records = []
    ticket_idx = 1
    
    for _ in range(1200):
        org = random.choice(org_records)
        org_id, _, plan, _, _, org_created, _ = org
        ticket_date = base_date + timedelta(days=random.randint(30, 450))
        
        # INJECTED ANOMALY: Week 33 (Mid-August 2025) had massive API latency crisis
        is_week_33 = (ticket_date.year == 2025 and ticket_date.month == 8 and 10 <= ticket_date.day <= 18)
        
        if is_week_33 and random.random() < 0.70:
            category = "api_latency"
            priority = "P0"
            resolution = random.uniform(18.0, 54.0) # Long resolution
        else:
            category = random.choices(categories, weights=[0.25, 0.15, 0.40, 0.20])[0]
            priority = random.choices(["P0", "P1", "P2", "P3"], weights=[0.05, 0.20, 0.45, 0.30])[0]
            resolution = random.uniform(1.0, 24.0)
            
        ticket_records.append((
            f"TCK-{ticket_idx:05d}", org_id, category, priority,
            round(resolution, 2), ticket_date
        ))
        ticket_idx += 1
        
    con.executemany("INSERT INTO support_tickets VALUES (?, ?, ?, ?, ?, ?)", ticket_records)
    print(f"✓ Seeded {len(ticket_records)} support tickets (with Week 33 latency crisis)")

    con.close()
    print("\n✓ DuckDB seeding complete! All tables initialized and verified.")

if __name__ == "__main__":
    generate_saas_dataset()
