# Changelog

## v13.7.0
- Add revenue source tools: GetRevenueSourcesFromIdentifiers and GetSecuritiesFromRevenueSourceIds.
- `get_securities_from_revenue_source_ids` returns a `ratings_summary` for each revenue source, which counts each rating type's latest ratings across its securities that have ratings of that type. Only securities that ratings data comes back for are counted: `securities_in_summary` of the revenue source's `security_count` securities. The rest have no ratings, aren't accessible to the user, or their request failed. They are different from `NR`, which counts securities with ratings of a type but no latest rating. A failed ratings request, or one whose response doesn't parse, only leaves out its own securities, with an error saying how many, instead of failing the tool. A revenue source can back over 1,000 securities, so this avoids a follow-up `get_security_ratings_from_identifiers` call per batch of securities. The ratings are fetched 100 securities per request, up to 10 requests at a time, and each security once.
- Limit `revenue_source_ids` of `get_securities_from_revenue_source_ids` to 50.
- Make `RatingTypeData.latest` optional, so that ratings with no rating marked as latest no longer fail to parse.
- Fix `get_issuer_ratings_from_identifiers` dropping identifiers that resolve to the same entity as another identifier. Each such identifier now gets the entity's ratings, and the entity is fetched once.

## v13.6.1
- `estimate_search` for the VA estimates call and the VA surprise call isn't optional, so it shouldn't be an optional field in the tool.

## v13.6.0
- Limit every tool's `identifiers` argument to 50 identifiers per call (10 for `get_visible_alpha_segments_from_identifiers`). The limit is in each tool's schema (`maxItems`), and a call over it fails argument validation before any request is made. The Visible Alpha and SNL endpoints already rejected larger requests. Other tools previously accepted up to 100, the API's identifier-resolution limit, and now share the same default of 50.
- Limit `transaction_ids` of `get_mergers_info_from_transaction_ids` and `security_identifiers` of `get_security_ratings_from_identifiers` to 100, matching their endpoints. Limit `get_owners_from_identifiers` and `get_holdings_from_identifiers` to 50 `identifiers` and 50 filter companies (`owner_company_identifiers`, `held_company_identifiers`), half each of the 100-identifier resolution call they share.
- Limit `person_ids` of `get_professionals_from_person_ids` to 50 and `transaction_ids` of `get_rounds_of_funding_info_from_transaction_ids` to 10. Each id costs its own requests (for a funding round: the round, the target's advisors, and one per investor), so the limits bound how many API requests one call makes.

## v13.5.0
- Added "sources" to financial statement response which links to CapitalIQ UI.

## v13.4.1
- Cleaned up the list of permissions, including PremiumFinancialsPermission.

## v13.4.0
- Add ownership tools: `get_owners_from_identifiers`, `get_holdings_from_identifiers`, and `get_insider_activity_from_identifiers`.

## v13.3.0
- Add `GetSnlBankRegFinancialLineItemFromIdentifiers` (`get_snl_bankreg_financial_line_item_from_identifiers`), a tool gated on the new `SnlBankRegPermission` and not yet registered in `ALL_TOOLS`, that fetches bank regulatory line items (Call Reports, Y-9C, Y-9LP/SP, NCUA 5300/5310) from S&P SNL using semantic search.
- List line item aliases in a fixed (sorted) order, so the `get_financial_line_item_from_identifiers` schema is the same in every process.

## v13.2.0
- Add `CompanyScreenerPermission` for company screener beta users.

## v13.1.0
- Add RatingsTrialPermission to limit rated universe for trial users.

## v13.0.1
- Fix line item, statement, and segment validators to handle null `num_months`, and null `period_end_date` for line items and segments

## v13.0.0
- **Breaking:** Unify "business relationships" into "relationships". The tool
  `get_business_relationship_from_identifiers` is now `get_relationship_from_identifiers`, and its
  `business_relationship` parameter is now `relationship_type`. The `RelationshipPermission` entitlement
  has been split into `BusinessRelationshipsPermission` and `CompanyRelationshipsPermission`.
- Adds new relationships types to the relationship tools: `fund_sponsor`, `sponsored_fund`, `fund_family`, `fund_family_member`,
  `fund_distributor`, `distributed_fund`, `fund_investment_advisor`, `advised_fund`; and two new
  response statuses: `pending` and `cancelled`.
- Relationship tools now surface a `relationship_subtype` for each relationship, where applicable.

## v12.0.1
 - Total capital raised in a round of funding is always USD, regardless of the round's normal currency.

## v12.0.0
 - **Breaking:** Change `get_consensus_estimates_from_identifiers` and `get_guidance_from_identifiers` to work like the line items tool: each tool now requires a specific estimate line item to return data.

## v11.2.0
- Update errors in tool call results to include company information - in particular,
  company name, ticker, and country.

## v11.1.0
- Add `CompanyRelationshipsPermission` and corporate tree tools: `get_ultimate_parent_paths_from_identifiers` and `search_corporate_tree_from_identifiers`.

## v11.0.0
- Visible Alpha surprise tool is now available.

## v10.2.0
- Expand line items to support current metrics in CIQ Performance analysis.

## v10.1.1
- Update `get_issuer_ratings_from_identifiers` to explicitly state ISO alpha-3 codes for Germany

## v10.1.0
- `get_earnings_from_identifiers` with `earnings_timeframe` `latest` or `next` now returns the same `earnings_calls` list as `all`, holding the one matching call.

## v10.0.0
- **Breaking:** `Company.key_developments` takes `key_dev_category` as a `KeyDevCategoryType` instead of a string.
- **Breaking:** Replace `get_latest_earnings_from_identifiers` and `get_next_earnings_from_identifiers` with `get_earnings_from_identifiers(earnings_timeframe=all|latest|next)`.
- Add `event_type`, `transcripts_only` and `has_transcript` to `get_key_devs_from_identifier` and `Company.key_developments` to find and fetch transcripts of non-earnings events. `event_type` overrides `key_dev_category`. Needs the matching server release.
- Describe each `key_dev_category` and `event_type` value in the tool schema, and shorten the key devs and transcript tool descriptions.

## v9.0.3
- Update `total_debt_to_capital` dataitemid to align with CIQ Pro (4186).

## v9.0.2
- Improve tools descriptions of `get_consensus_estimates_from_identifiers`, `get_guidance_from_identifiers`, `get_consensus_target_price_from_identifiers`, and  `get_analyst_recommendations_from_identifiers` tools.

## v9.0.1
- Change issuer ratings tool to prefer ISO code for country inputs.

## v9.0.0
- Handle nullable columns in prices and market cap server responses.
- Breaking changes:
  - `HistoryMetadataResp.currency` is now `str | None` (was `str`).
  - `HistoryMetadataResp.symbol` is now `str | None` (was `str`).
  - `HistoryMetadataResp.exchange_name` is now `str | None` (was `str`).
  - `TradingItem.exchange_code` now returns `str | None` (was `str`).
  - `Ticker.ticker` now returns `str | None` (was `str`).

## v8.1.3
- Add `--api-host` option to the local mcp server.

## v8.1.2
- Surface `requested_line_item` in tool responses for CIQ line items, VA line items, and VA estimates. The field echoes back the line item (or estimate) the caller asked for. Prefers the server's value when available, falls back to the tool input.

## v8.1.1
- Add `last_close_tev_to_ebit`, `last_close_tev_to_ebitda`, `ev_to_employees`, and `ev_to_total_revenue` line items.

## v8.1.0
- Add optional `kid` parameter to `Client`, stamped on the private-key-JWT client assertion so
  users with more than one active public key (e.g. mid key-rotation) can authenticate. Also
  available as `--kid` on the local MCP server and as `AUTH_KID` on the proxy MCP server.

## v8.0.2
- Reject non-string `line_item` values in `get_financial_line_item_from_identifiers` before they reach `.lower()`. A list now returns a clear "one line item per call" validation error instead of an `AttributeError` crash (KFINANCE-MCP-5D).

## v8.0.1
- Add source link note to VA estimates tool response so LLMs format values with sources as clickable links.

## v8.0.0
- **Breaking:** Replace `requests` and `httpx` with `httpx2`. HTTP errors from `KFinanceApiClient` (and so from the object API, e.g. `Ticker`, `Company`, group objects, and token refresh) are now raised as `httpx2.HTTPStatusError` instead of `requests.exceptions.HTTPError`. Network errors change the same way (e.g. `requests.ConnectionError` -> `httpx2.ConnectError`). LLM tool calling is unaffected.
- Send the refresh token to `/oauth2/refresh` in a POST body instead of the URL query string, so it no longer appears in access logs or in httpx2's INFO request logs. This also applies to the proxy MCP server; a custom `AUTH_REFRESH_URL` must accept POST.

## v7.2.3
- Add RatingsPermission.

## v7.2.2
- Add source to estimate line item response object.

## v7.2.1
- Coerce common incorrect param values like cash_flow -> cashflow

## v7.2.0
- Add GetSecurityRatingsFromIdentifiers

## v7.1.2
- Fix swapped `dataitemid`/`spgi_name` for `gain_from_sale_of_assets` and
  `gain_from_sale_of_investments` line item metadata.

## 7.1.1
- Fix quarter parameter type mismatch: remove `AfterValidator` from `ValidQuarter` so `model_dump()` on MCP server side outputs strings.

## 7.1.0
- Add additional data items to `get_mergers_info_from_transaction_ids` tool call response.
- Add `include_comments` parameter to `get_mergers_info_from_transaction_ids` tool call.

## v7.0.2
- Modify GetIssuerRatingsFromIdentifiers tool description.

## v7.0.1
- Add 'source' to GetIssuerRatingsFromIdentifiers

## v7.0.0
- Include `status`, `start_date`, `target`, and `buyers` fields in `get_mergers_from_identifiers` 
  tool call response and `MergerOrAcquisition` object.
- Replace merger info tool call with a batch version named `get_mergers_info_from_transaction_ids`,
  which also supports the option of including advisors in the response
- Breaking changes:
- Remove `get_advisors_for_company_in_transaction_from_identifier` tool, since it is redundant with
  the `include_advisors` parameter on `get_mergers_info_from_transaction_ids`.
  - `merger_title` field has been removed from the `MergerOrAcquisition` object
  type and the `MergerSummary` type, since the newly added fields make that field
  redundant.
  - `get_merger_info_from_transaction_id` tool call has been removed.
  - `get_advisors_for_company_in_transaction_from_identifier` tool call has been removed.

## v6.7.0
- Add GetIssuerRatingsFromIdentifiers

## v6.6.3
- Gracefully handle stringified `identifiers` params

## v6.6.2
- Split GetEstimatesFromIdentifiersResp into CIQ and VA variants

## v6.6.1
- Group estimates by ticker/company in estimates response

## v6.6.0
- Add GetVisibleAlphaConsensusEstimatesFromIdentifiers
- Add GetVisibleAlphaFinancialLineItemFromIdentifiers
- Add GetVisibleAlphaSegmentsFromIdentifiers

## v6.5.2
- Fix fiscal year/quarter params not being passed correctly to the estimates API (start_year → fiscal_start_year, etc.)

## v6.5.1
- Change M&A tool descriptions and prompts.py for M&A performance improvement

## v6.5.0
- Add date range parameter to support filtering when listing company mergers

## v6.4.1
- Change ValidQuarter enum from integer to string for Gemini compatibility

## v6.4.0
- Add MCP proxy integration example

## v6.3.0
- Add GetProfessionalsFromIdentifiers and GetProfessionalsFromPersonIds tools

## v6.2.1
- Add streamable-http option to local mcp server.

## v6.2.0
- Add GetKeyDevsFromIdentifier

## v6.1.3
- Bump asyncer to 0.0.17

## v6.1.2
- Update revenue aliases

## v6.1.1
- Upgrade cachetools from v6 to v7

## v6.1.0
- Add GetFinancialAuditorsFromIdentifiers

## v6.0.1
- Update fastmcp from 2.x to 3.2

## v6.0.0
- Update tool call results to include company information - in particular, 
  company name, ticker, and country
- Breaking changes:
  - The result type of identifier-based tool calls has been modified.

## v5.1.4
- Update tools to gracefully handle more errors

## v5.1.3
- Bump fastmcp and langchain dependencies

## v5.1.2
- Update tools to more gracefully handle errors

## v5.1.1
- Change MergerInfo consideration to Optional

## v5.1.0
- Add target price and analyst recommendation tools

## v5.0.0
- Add async versions for all tool calls and use them as defaults
- Sync versions call async versions via the `asyncer` library
- Breaking changes: 
  - If you work in an async framework, ensure that you use `Tool._arun` (async)
  instead of `Tool._run` (sync). Trying to call multiple tools in a row will 
  otherwise result in async loop related errors.
  - The `endpoint_tracker` has been moved from the `KfinanceApiClient` to
  the `KfinanceHttpxClient`.

## v4.1.4
- Add estimates tools

## v4.1.3
- Refactor Rounds of Funding tools and fix total_capital_raised

## v4.1.2
- Add line item example with multiple line items

## v4.1.1
- Update line item, statement, and segment tool descriptions for fiscal period lookup

## v4.1.0
- Add Rounds of Funding tools

## v4.0.0
- Update line items, statements, and segments models for fiscal period lookup

## v3.2.20
- Relax fastmcp version constraint

## v3.2.19
- Updated tool descriptions to be more descriptive and include examples

## v3.2.18
- Add info on how to fetch transcripts to earnings call tools

## v3.2.17
- Shorten `get_advisors_for_company_in_transaction_from_identifier` tool name.

## v3.2.16
- Allow None and "NaN" for DecimalWithValue

## v3.2.15
- Add smart line item validation with intelligent suggestions and descriptions to reduce token consumption by 75%

## 3.2.14
- Fix Capitalizations validator to handle nulls

## 3.2.13
- Fix Prices validator to handle null OHLC price data

## 3.2.12
- Remove multiples line item support

## 3.2.11
- Add Handling of status code 400 for Capitalizations, Modify EV/TEV ratio to target quarterly or LTM

## 3.2.10
- Add CIQ company_id to GetInfoFromIdentifiersResp

## v3.2.9
- Update tool descriptions for line items, segments, and statements to mention that all period-based inputs and outputs refer only to the calendar year.

## v3.2.8
- Add support for None to LineItemResponse & empty behavior for line items, segments, and statements

## v3.2.7
- Fix validator for UnifiedIdTripleResponse

## v3.2.6
- Return pydantic models from KfinanceTool._run

## v3.2.5
- Add requested EV ratio line items

## v3.2.4
- Add Mergers & Acquisitions tools to ALL_TOOLS

## v3.2.3
- Disable low level MCP SDK input validation

## v3.2.2
- Use ValidQuarter for statement and line item tools

## v3.2.1
- Add Company Intelligence tools to ALL_TOOLS

## v3.2.0
- Add Company Intelligence tools

## v3.1.1
- Update client base prompt

## v3.1.0
- Use unified endpoint for company resolution

## v3.0.3
- Add LineItemResponse model

## v3.0.2
- Add kfinance.mcp back to simplify transition to 3.0

## v3.0.1
- Add Private Company Financials Permissions and descriptions

## v3.0.0
- Add tool calls that accept lists of identifiers.

## v2.9.0
- Limit FastMCP version

## v2.8.0
- Add currency to get_capitalization and get_prices tools.

## v2.7.0
 - Expose a new list of LLM tools `grounding_tools` that return a list of all endpoint urls called

## v2.6.5
 - Add competitor company_name

## v2.6.4
- Add transcript permission and update accepted_permissions type to set[Permission]

## v2.6.3
- Bump urllib3 to 2.5 to address CVEs

## v2.6.2
 - Safely check for incomplete merger information

## v2.6.1
 - Remove get_earnings_call_datetimes_from_identifier tool

## v2.6.0
 - Add mergers & acquisitions.

## v2.5.0
 - Add competitors function and llm tools

## v2.4.4
- Replace `cached_property` with `property` to enable batching

## v2.4.3
- Improve MCP tool build process

## v2.4.2
- Update missing permission warning

## v2.4.1
- Fix SegmentsPermission typo

## v2.4.0
- Add MCP server

## v2.3.1
- Add llm tools for retrieving earnings and transcripts

## v2.3.0
- Add earnings and transcript objects

## v2.2.5
- Add parsing for relationship response with name

## v2.2.4
- Add segments as llm tools

## v2.2.3
- Change segments return type to nested dictionary

## v2.2.2
- Add segments

## v2.2.1
- Make number of employees optional to reflect backend changes

## v2.2.0
- Replace get company id, get security id, get trading item id tools with resolve identifier tool

## v2.1.2
- Allow batch executor to handle multiple requests

## v2.1.1
- Use cachetools cache

## v2.1.0
- Filter llm tools by user permissions

## v2.0.2
- Add Client.tickers() method for ticker industry filters for ISRCS and GICS

## v2.0.1
- Fix readthedocs integration for llm tools.

## v2.0.0
- Refactor llm tools to use langchain `BaseTool`.

## v1.2.2
- Add tabulate and pydantic as dependencies

## v1.2.1
- Add fetch for industry_code, industry_classification and gics_code.

## v1.2.0
- Add batch requests for iterable classes

## v1.1.0
- Add market cap, TEV, and shares outstanding

## v1.0.3
- Fix typo for get_history_metadata_from_identifier.

## v1.0.2
- Relaxing requirements for urllib3 dependency.

## v1.0.1
- Correct installation instructions in README.

## v1.0.0
- Initial public release

## v0.99.1
- Update llm tools to use identifier instead of ticker

## v0.99.0
- Initial KFinance Client
