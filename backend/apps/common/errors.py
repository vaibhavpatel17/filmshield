"""RFC 9457 problem responses. Unhandled errors never expose internal details."""

from http import HTTPStatus

from rest_framework.views import exception_handler


def problem_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None  # Django returns a bare 500 because DEBUG is off.
    body = {
        "title": HTTPStatus(response.status_code).phrase,
        "status": response.status_code,
        "request_id": getattr(context["request"], "request_id", None),
    }
    data = response.data
    if isinstance(data, dict) and set(data) == {"detail"}:
        body["detail"] = str(data["detail"])
    else:
        body["errors"] = data
    response.data = body
    response.content_type = "application/problem+json"
    return response
