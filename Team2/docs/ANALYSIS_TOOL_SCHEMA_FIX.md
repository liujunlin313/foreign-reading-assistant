# Analysis Tool Schema Fix

## Scope
Fix structured-output validation failures in `explain_word` and `analyze_paragraph`,
and correct the Agent adapter's word sentence/context mapping.

## Changes
- Word and paragraph prompts now use the exact Pydantic field names.
- AnalysisService loads the prompt files and appends the active JSON Schema and
  required-field list to each model request.
- JSON parsing accepts plain or fenced JSON, while still rejecting incomplete or
  non-object output.
- A schema/JSON failure triggers one targeted repair request containing the actual
  validation error and schema. Transient network failures use bounded retries.
- Cache namespace and prompt version changed to `analysis-v3` to avoid reusing
  results created under the mismatched contract.
- Agent `explain_word` accepts an optional exact `sentence` separately from wider
  `context`; the service adapter passes both correctly.
- The API word route forwards the requested exam and proficiency level.

## Verification
- Python compile check: passed for backend application modules.
- Automated tests: 22 passed.
- Added regression tests cover valid word output, paragraph schema repair, and
  schema field alignment.

## Verification boundary
Tests use a deterministic fake DeepSeek client. They validate the application
contract and repair flow, not a live DeepSeek API request. A live request still
requires the user's local `DEEPSEEK_API_KEY`.
