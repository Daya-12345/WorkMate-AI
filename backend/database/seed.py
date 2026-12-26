"""Idempotent synthetic employee and leave seed script."""

import asyncio
from datetime import date
import logging
import sys
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.connection import AsyncSessionLocal, close_db
from backend.database.models import Employee, LeaveBalance, LeaveHistory

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


class SeedEmployee(TypedDict):
    employee_id: str
    full_name: str
    email: str
    department: str
    designation: str
    joining_date: date
    casual_leave: int
    sick_leave: int
    earned_leave: int


class SeedLeaveHistory(TypedDict):
    employee_id: str
    leave_type: str
    start_date: date
    end_date: date
    number_of_days: int
    status: str


SYNTHETIC_EMPLOYEES: list[SeedEmployee] = [
    {
        "employee_id": "E101",
        "full_name": "Arun Kumar",
        "email": "arun.kumar@example.com",
        "department": "IT",
        "designation": "Senior Systems Engineer",
        "joining_date": date(2022, 3, 15),
        "casual_leave": 8,
        "sick_leave": 5,
        "earned_leave": 12,
    },
    {
        "employee_id": "E102",
        "full_name": "Priya Sharma",
        "email": "priya.sharma@example.com",
        "department": "HR",
        "designation": "HR Business Partner",
        "joining_date": date(2021, 7, 1),
        "casual_leave": 6,
        "sick_leave": 4,
        "earned_leave": 10,
    },
    {
        "employee_id": "E103",
        "full_name": "Karthik Raj",
        "email": "karthik.raj@example.com",
        "department": "Finance",
        "designation": "Financial Analyst",
        "joining_date": date(2020, 11, 10),
        "casual_leave": 10,
        "sick_leave": 6,
        "earned_leave": 15,
    },
    {
        "employee_id": "E104",
        "full_name": "Meena Devi",
        "email": "meena.devi@example.com",
        "department": "Engineering",
        "designation": "Backend Engineer",
        "joining_date": date(2023, 1, 20),
        "casual_leave": 7,
        "sick_leave": 5,
        "earned_leave": 12,
    },
    {
        "employee_id": "E105",
        "full_name": "Rahul Verma",
        "email": "rahul.verma@example.com",
        "department": "Operations",
        "designation": "Operations Lead",
        "joining_date": date(2021, 9, 5),
        "casual_leave": 9,
        "sick_leave": 4,
        "earned_leave": 14,
    },
]

SYNTHETIC_LEAVE_HISTORY: list[SeedLeaveHistory] = [
    {
        "employee_id": "E101",
        "leave_type": "Casual Leave",
        "start_date": date(2026, 1, 12),
        "end_date": date(2026, 1, 13),
        "number_of_days": 2,
        "status": "Approved",
    },
    {
        "employee_id": "E102",
        "leave_type": "Sick Leave",
        "start_date": date(2026, 2, 4),
        "end_date": date(2026, 2, 4),
        "number_of_days": 1,
        "status": "Approved",
    },
    {
        "employee_id": "E103",
        "leave_type": "Earned Leave",
        "start_date": date(2026, 3, 20),
        "end_date": date(2026, 3, 24),
        "number_of_days": 5,
        "status": "Pending",
    },
    {
        "employee_id": "E104",
        "leave_type": "Casual Leave",
        "start_date": date(2026, 2, 18),
        "end_date": date(2026, 2, 19),
        "number_of_days": 2,
        "status": "Rejected",
    },
    {
        "employee_id": "E105",
        "leave_type": "Earned Leave",
        "start_date": date(2026, 4, 6),
        "end_date": date(2026, 4, 8),
        "number_of_days": 3,
        "status": "Pending",
    },
]


async def seed_database(session: AsyncSession) -> tuple[int, int]:
    """Insert synthetic employees, leave balances, and leave history idempotently."""
    employees_added = 0
    history_added = 0

    for item in SYNTHETIC_EMPLOYEES:
        existing_emp = await session.scalar(
            select(Employee).where(Employee.employee_id == item["employee_id"])
        )
        if existing_emp is None:
            employee = Employee(
                employee_id=item["employee_id"],
                full_name=item["full_name"],
                email=item["email"],
                department=item["department"],
                designation=item["designation"],
                joining_date=item["joining_date"],
            )
            session.add(employee)
            await session.flush()

            balance = LeaveBalance(
                employee_id=item["employee_id"],
                casual_leave=item["casual_leave"],
                sick_leave=item["sick_leave"],
                earned_leave=item["earned_leave"],
            )
            session.add(balance)
            employees_added += 1
        else:
            # Ensure leave balance exists if missing, without overwriting existing values.
            existing_balance = await session.scalar(
                select(LeaveBalance).where(
                    LeaveBalance.employee_id == item["employee_id"]
                )
            )
            if existing_balance is None:
                session.add(
                    LeaveBalance(
                        employee_id=item["employee_id"],
                        casual_leave=item["casual_leave"],
                        sick_leave=item["sick_leave"],
                        earned_leave=item["earned_leave"],
                    )
                )

    for entry in SYNTHETIC_LEAVE_HISTORY:
        existing_history = await session.scalar(
            select(LeaveHistory).where(
                LeaveHistory.employee_id == entry["employee_id"],
                LeaveHistory.leave_type == entry["leave_type"],
                LeaveHistory.start_date == entry["start_date"],
                LeaveHistory.end_date == entry["end_date"],
            )
        )
        if existing_history is None:
            session.add(LeaveHistory(**entry))
            history_added += 1

    await session.commit()
    return employees_added, history_added


async def run_seed() -> None:
    """Open an async session, run seeding, and close connections."""
    try:
        async with AsyncSessionLocal() as session:
            employees_added, history_added = await seed_database(session)
            logger.info(
                "Seed complete: %d employee(s) added, %d leave history record(s) added.",
                employees_added,
                history_added,
            )
    except SQLAlchemyError as exc:
        logger.error("Database error during seeding: %s", exc)
        raise
    finally:
        await close_db()


def main() -> None:
    """CLI entrypoint for synthetic database seeding."""
    try:
        asyncio.run(run_seed())
    except Exception as exc:
        logger.error("Seeding failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
