"""Deterministic synthetic seeds for development and testing."""

from uuid import UUID

import asyncpg

# Deterministic synthetic IDs
ACTOR_RESIDENT_ID = UUID("00000000-0000-0000-0000-000000000001")
ACTOR_ASSISTANT_ID = UUID("00000000-0000-0000-0000-000000000002")
RESIDENT_ID = UUID("00000000-0000-0000-0000-000000000010")
PROPERTY_ID = UUID("00000000-0000-0000-0000-000000000020")
CONTRACTOR_ID = UUID("00000000-0000-0000-0000-000000000099")
TICKET_ID = UUID("00000000-0000-0000-0000-000000000100")


async def seed_deterministic_fixtures(conn: asyncpg.Connection) -> dict[str, UUID]:
    """Seed synthetic actors, residents, properties, contractors, and tickets."""
    # 1. Actors
    await conn.execute(
        """
        INSERT INTO actors (id, name, role, email, phone)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (id) DO NOTHING;
        """,
        ACTOR_RESIDENT_ID,
        "Ahmad Khan",
        "RESIDENT",
        "ahmad.khan@example.com",
        "+923001234567",
    )
    await conn.execute(
        """
        INSERT INTO actors (id, name, role, email, phone)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (id) DO NOTHING;
        """,
        ACTOR_ASSISTANT_ID,
        "MIRA Assistant",
        "ASSISTANT",
        "assistant@mira.agent",
        "+923000000000",
    )

    # 2. Properties
    await conn.execute(
        """
        INSERT INTO properties (id, name, address, timezone)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (id) DO NOTHING;
        """,
        PROPERTY_ID,
        "Gulberg Heights",
        "Block B, Gulberg III, Lahore, Pakistan",
        "Asia/Karachi",
    )

    # 3. Residents
    await conn.execute(
        """
        INSERT INTO residents (id, actor_id, first_name, last_name, phone, email, unit_number, access_instructions, communication_preference)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
        ON CONFLICT (id) DO NOTHING;
        """,
        RESIDENT_ID,
        ACTOR_RESIDENT_ID,
        "Ahmad",
        "Khan",
        "+923001234567",
        "ahmad.khan@example.com",
        "Apartment 4B",
        "Call gate security upon arrival. Intercom 402.",
        "VOICE",
    )

    # 4. Maintenance Ticket
    await conn.execute(
        """
        INSERT INTO maintenance_tickets (id, resident_id, property_id, category, priority, title, description, status, lock_version)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
        ON CONFLICT (id) DO NOTHING;
        """,
        TICKET_ID,
        RESIDENT_ID,
        PROPERTY_ID,
        "PLUMBING",
        "STANDARD",
        "Leaking Under-Sink Pipe",
        "Slow drip under master bathroom sink creating puddle inside cabinet.",
        "OPEN",
        1,
    )

    return {
        "actor_resident_id": ACTOR_RESIDENT_ID,
        "actor_assistant_id": ACTOR_ASSISTANT_ID,
        "property_id": PROPERTY_ID,
        "resident_id": RESIDENT_ID,
        "contractor_id": CONTRACTOR_ID,
        "ticket_id": TICKET_ID,
    }
