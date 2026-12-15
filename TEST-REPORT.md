# Local test report
- 6 Python unittest cases passed: overlay validation, invalid overlay rejection, script stage and recovery, dispatch payload, run/artifact lookup, ambiguous dispatch protection.
- JavaScript syntax checks: app.js and sw.js passed.
- Python syntax check passed.
- HTTP smoke test passed: HTML route, unauthorized API returns 401, authorized project creation persists.
- Gemini and GitHub calls in unit tests are mocked. No external AI call, real render, deployment or device installation was tested.
