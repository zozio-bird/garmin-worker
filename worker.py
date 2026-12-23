"""Worker quotidien : synchronisation Garmin (activites + poids)."""
import asyncio
from datetime import date, timedelta

import mistralai.workflows as workflows
from pydantic import BaseModel

GARMIN_BASE = "https://personal.connectapi.garmin.com"


class GarminSyncInput(BaseModel):
    days: int = 8
    limit: int = 50
    start: int = 0
    start_date: str | None = None
    end_date: str | None = None


@workflows.activity(
    name="fetch_garmin_data",
    start_to_close_timeout=timedelta(minutes=10),
    retry_policy_max_attempts=2,
)
async def fetch_garmin_data(
    days: int = 8,
    limit: int = 50,
    start: int = 0,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    import os

    import httpx

    api_key = os.environ.get("GARMIN_API_KEY", "")
    today_s = end_date or date.today().isoformat()
    start_s = start_date or (date.fromisoformat(today_s) - timedelta(days=days)).isoformat()

    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(
            f"{GARMIN_BASE}/personalapitoken-service/personal-api/personal-api-key/token",
            headers={"Authorization": f"ApiKey {api_key}"},
        )
        r.raise_for_status()
        token = r.text.strip()
        headers = {"Authorization": f"Bearer {token}"}

        acts = await client.get(
            f"{GARMIN_BASE}/activitylist-service/activities/search/activities",
            params={
                "startDate": start_s,
                "endDate": today_s,
                "start": start,
                "limit": limit,
            },
            headers=headers,
        )
        activities = acts.json() if acts.status_code == 200 else {"_error": acts.status_code}

        w = await client.get(
            f"{GARMIN_BASE}/weight-service/weight/all/{start_s}/{today_s}",
            headers=headers,
        )
        weight = w.json() if w.status_code == 200 else {"_error": w.status_code}

    return {"date": today_s, "from": start_s, "activities": activities, "weight": weight}


@workflows.workflow.define(name="garmin-daily-sync")
class GarminDailySync:
    @workflows.workflow.entrypoint
    async def run(self, input: GarminSyncInput) -> dict:
        return await fetch_garmin_data(
            input.days, input.limit, input.start, input.start_date, input.end_date
        )


async def main() -> None:
    await workflows.run_worker([GarminDailySync])


if __name__ == "__main__":
    asyncio.run(main())
