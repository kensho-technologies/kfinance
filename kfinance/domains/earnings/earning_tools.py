from collections import defaultdict
from textwrap import dedent
from typing import Type

import httpx2
from pydantic import BaseModel, Field

from kfinance.async_batch_execution import AsyncTask, batch_execute_async_tasks
from kfinance.client.id_resolution import unified_fetch_id_triples
from kfinance.client.models.type_aliases import Source
from kfinance.client.permission_models import Permission
from kfinance.domains.earnings.earning_models import EarningsCallResp, EarningsTimeframe
from kfinance.integrations.tool_calling.tool_calling_models import (
    KfinanceTool,
    ToolArgsWithIdentifiers,
    ToolRespWithIdInfoAndErrors,
)


class GetTranscriptFromKeyDevIdArgs(BaseModel):
    """Tool argument with a key_dev_id."""

    key_dev_id: int = Field(description="The key_dev_id of the event")


class GetTranscriptFromKeyDevIdResp(BaseModel):
    transcript: str
    sources: list[Source] = Field(default_factory=list)


class GetTranscriptFromKeyDevId(KfinanceTool):
    name: str = "get_transcript_from_key_dev_id"
    description: str = dedent("""
        Get the transcript text of a company event by key_dev_id, such as an earnings call, M&A call, investor day or conference presentation (not an exhaustive list). Earnings call ids come from get_earnings_from_identifiers; all other ids come from get_key_devs_from_identifier (has_transcript is true).
    """).strip()
    args_schema: Type[BaseModel] = GetTranscriptFromKeyDevIdArgs
    accepted_permissions: set[Permission] | None = {Permission.TranscriptsPermission}

    async def _arun(self, key_dev_id: int) -> GetTranscriptFromKeyDevIdResp:
        """"""
        return await get_transcript_from_key_dev_id(
            key_dev_id=key_dev_id,
            httpx_client=self.kfinance_client.httpx_client,
        )


class GetEarningsFromIdentifiersResp(ToolRespWithIdInfoAndErrors[EarningsCallResp]):
    pass


class GetEarningsFromIdentifiersArgs(ToolArgsWithIdentifiers):
    earnings_timeframe: EarningsTimeframe = Field(
        default=EarningsTimeframe.all,
        description="Which earnings calls to return: 'all' for every historical and upcoming call, 'latest' for only the most recent completed call, or 'next' for only the next scheduled call.",
    )


class GetEarningsFromIdentifiers(KfinanceTool):
    name: str = "get_earnings_from_identifiers"
    description: str = dedent("""
        Get earnings calls for a list of identifiers.

        Returns, per identifier, an 'earnings_calls' list of dictionaries with 'name' (str), 'key_dev_id' (int), and 'datetime' (str in ISO 8601 format with UTC timezone). Use the earnings_timeframe argument to control which calls are returned:
        - 'all' (default): every historical and upcoming earnings call
        - 'latest': only the most recent completed earnings call
        - 'next': only the next scheduled earnings call

        To fetch the full transcript, call get_transcript_from_key_dev_id with the key_dev_id.

        Examples:
        Query: "Get all earnings calls for Microsoft"
        Function: get_earnings_from_identifiers(identifiers=["Microsoft"])

        Query: "What was Microsoft's latest earnings call?"
        Function: get_earnings_from_identifiers(identifiers=["Microsoft"], earnings_timeframe="latest")

        Query: "When is Waste Management's next earnings call?"
        Function: get_earnings_from_identifiers(identifiers=["Waste Management"], earnings_timeframe="next")
    """).strip()
    args_schema: Type[BaseModel] = GetEarningsFromIdentifiersArgs
    accepted_permissions: set[Permission] | None = {
        Permission.EarningsPermission,
        Permission.TranscriptsPermission,
    }

    async def _arun(
        self,
        identifiers: list[str],
        earnings_timeframe: EarningsTimeframe = EarningsTimeframe.all,
    ) -> GetEarningsFromIdentifiersResp:
        """"""
        httpx_client = self.kfinance_client.httpx_client
        if earnings_timeframe == EarningsTimeframe.latest:
            return await get_latest_earnings_from_identifiers(
                identifiers=identifiers, httpx_client=httpx_client
            )
        if earnings_timeframe == EarningsTimeframe.next:
            return await get_next_earnings_from_identifiers(
                identifiers=identifiers, httpx_client=httpx_client
            )
        return await get_earnings_from_identifiers(
            identifiers=identifiers, httpx_client=httpx_client
        )


async def get_earnings_from_identifiers(
    identifiers: list[str],
    httpx_client: httpx2.AsyncClient,
) -> GetEarningsFromIdentifiersResp:
    """Fetch earnings for all identifiers."""

    id_triple_resp = await unified_fetch_id_triples(
        identifiers=identifiers, httpx_client=httpx_client
    )
    errors: dict[str, list[str]] = defaultdict(list)
    for identifier, error in id_triple_resp.errors.items():
        errors[identifier].append(error)

    tasks = [
        AsyncTask(
            func=fetch_earnings_from_company_id,
            kwargs=dict(
                company_id=id_triple.company_id,
                httpx_client=httpx_client,
            ),
            result_key=identifier,
        )
        for identifier, id_triple in id_triple_resp.identifiers_to_id_triples.items()
    ]

    await batch_execute_async_tasks(tasks=tasks)

    results: dict[str, EarningsCallResp] = dict()
    for task in tasks:
        if task.error:
            errors[task.result_key].append(task.error)
        else:
            results[task.result_key] = task.result

    return GetEarningsFromIdentifiersResp(
        identifier_results=results,
        identifier_errors=errors,
        identifier_info=id_triple_resp.identifiers_to_id_triples,
    )


async def get_latest_earnings_from_identifiers(
    identifiers: list[str],
    httpx_client: httpx2.AsyncClient,
) -> GetEarningsFromIdentifiersResp:
    """Fetch the latest (most recent) earnings call for all identifiers, as a list of one."""
    earnings_responses = await get_earnings_from_identifiers(
        identifiers=identifiers,
        httpx_client=httpx_client,
    )

    results: dict[str, EarningsCallResp] = dict()
    errors: dict[str, list[str]] = defaultdict(list, earnings_responses.identifier_errors)

    for identifier, earnings in earnings_responses.identifier_results.items():
        most_recent_earnings = earnings.most_recent_earnings
        if most_recent_earnings:
            results[identifier] = EarningsCallResp(earnings_calls=[most_recent_earnings])
        else:
            errors[identifier].append("No latest earnings available.")

    return GetEarningsFromIdentifiersResp(
        identifier_results=results,
        identifier_errors=errors,
        identifier_info=earnings_responses.identifier_info,
    )


async def get_next_earnings_from_identifiers(
    identifiers: list[str],
    httpx_client: httpx2.AsyncClient,
) -> GetEarningsFromIdentifiersResp:
    """Fetch the next scheduled earnings call for all identifiers, as a list of one."""
    earnings_responses = await get_earnings_from_identifiers(
        identifiers=identifiers,
        httpx_client=httpx_client,
    )

    results: dict[str, EarningsCallResp] = dict()
    errors: dict[str, list[str]] = defaultdict(list, earnings_responses.identifier_errors)

    for identifier, earnings in earnings_responses.identifier_results.items():
        next_earnings = earnings.next_earnings
        if next_earnings:
            results[identifier] = EarningsCallResp(earnings_calls=[next_earnings])
        else:
            errors[identifier].append("No next earnings available.")

    return GetEarningsFromIdentifiersResp(
        identifier_results=results,
        identifier_errors=errors,
        identifier_info=earnings_responses.identifier_info,
    )


async def fetch_earnings_from_company_id(
    company_id: int,
    httpx_client: httpx2.AsyncClient,
) -> EarningsCallResp:
    """Fetch earnings for one company_id."""
    url = f"/earnings/{company_id}"
    resp = await httpx_client.get(url=url)
    resp.raise_for_status()
    return EarningsCallResp.model_validate(resp.json())


async def get_transcript_from_key_dev_id(
    key_dev_id: int,
    httpx_client: httpx2.AsyncClient,
) -> GetTranscriptFromKeyDevIdResp:
    """Fetch raw transcript text for a key_dev_id."""
    url = f"/transcript/{key_dev_id}"
    resp = await httpx_client.get(url=url)
    resp.raise_for_status()
    transcript_data = resp.json()

    # Convert transcript components to raw text format (same as sync version)
    transcript_parts = []
    for component in transcript_data.get("transcript", []):
        person_name = component.get("person_name", "")
        text = component.get("text", "")
        transcript_parts.append(f"{person_name}: {text}")

    transcript_text = "\n\n".join(transcript_parts)
    return GetTranscriptFromKeyDevIdResp(
        transcript=transcript_text, sources=transcript_data.get("sources", [])
    )
