"""An unknown pickup task reports not found instead of raising."""

import httpx2 as httpx


def _gateway_404(crew, crew_id, method, path, **_kwargs):
    request = httpx.Request(method, f"http://gs-test-crew:5476{path}")
    raise httpx.HTTPStatusError(
        "Client error '404 Not Found'",
        request=request,
        response=httpx.Response(404, request=request),
    )


def test_pickup_unknown_task_reports_not_found(make_task_service):
    result = make_task_service(_gateway_404).pickup("00000000", "c1")

    assert "not found" in result["error"].lower()
    assert result["task_id"] == "00000000"
    assert result["crew_id"] == "c1"


def test_pickup_other_gateway_errors_still_raise(make_task_service):
    def gateway_500(crew, crew_id, method, path, **_kwargs):
        request = httpx.Request(method, f"http://gs-test-crew:5476{path}")
        raise httpx.HTTPStatusError(
            "Server error '500 Internal Server Error'",
            request=request,
            response=httpx.Response(500, request=request),
        )

    try:
        make_task_service(gateway_500).pickup("00000000", "c1")
    except httpx.HTTPStatusError as exc:
        assert exc.response.status_code == 500
    else:
        raise AssertionError("a 500 from the gateway must not be reported as not found")
