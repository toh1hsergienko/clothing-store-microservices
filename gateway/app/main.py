
import logging
import os
import httpx

from fastapi import FastAPI, Request, Body
from fastapi.responses import Response, JSONResponse


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


app = FastAPI(
    title="Clothing Store API Gateway",
    description="Единая точка входа для микросервисов магазина одежды",
    version="1.0.0",
)



# Адреса микросервисов
SERVICES = {
    "catalog": os.getenv(
        "CATALOG_URL",
        "http://127.0.0.1:8001",
    ),
    "inventory": os.getenv(
        "INVENTORY_URL",
        "http://127.0.0.1:8002",
    ),
    "payment": os.getenv(
        "PAYMENT_URL",
        "http://127.0.0.1:8003",
    ),
    "order": os.getenv(
        "ORDER_URL",
        "http://127.0.0.1:8004",
    ),
}


HTTP_METHODS = [
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
]


# --------------------------------------------------
# Проксирование запросов
# --------------------------------------------------

async def proxy_request(
    request: Request,
    service_name: str,
    path: str,
):
    service_url = SERVICES[service_name]

    url = f"{service_url}/{path.lstrip('/')}"

    # Получаем заголовки исходного запроса
    headers = dict(request.headers)

    # Удаляем заголовки, которые не нужно передавать
    headers.pop("host", None)
    headers.pop("content-length", None)
    headers.pop("connection", None)

    # Получаем тело запроса
    body = await request.body()

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:

            upstream_response = await client.request(
                method=request.method,
                url=url,
                params=request.query_params,
                content=body,
                headers=headers,
            )

        # Получаем заголовки ответа микросервиса
        response_headers = dict(upstream_response.headers)

        # Удаляем транспортные заголовки
        response_headers.pop("content-length", None)
        response_headers.pop("content-encoding", None)
        response_headers.pop("transfer-encoding", None)
        response_headers.pop("connection", None)

        logger.info(
            "Gateway: %s %s -> %s (%s)",
            request.method,
            request.url.path,
            service_name,
            upstream_response.status_code,
        )

        return Response(
            content=upstream_response.content,
            status_code=upstream_response.status_code,
            headers=response_headers,
        )

    except httpx.TimeoutException:
        logger.error(
            "Gateway timeout: service %s",
            service_name,
        )

        return JSONResponse(
            status_code=504,
            content={
                "detail": "Upstream service timeout",
                "service": service_name,
            },
        )

    except httpx.RequestError as exc:
        logger.error(
            "Gateway connection error: %s",
            str(exc),
        )

        return JSONResponse(
            status_code=503,
            content={
                "detail": "Service temporarily unavailable",
                "service": service_name,
            },
        )


# --------------------------------------------------
# Регистрация маршрутов
# --------------------------------------------------

def register_proxy_routes(
    base_path: str,
    service_name: str,
    upstream_prefix: str,
):

    def make_endpoint(method: str, is_path: bool):

        # POST, PUT и PATCH могут принимать JSON
        if method in ["POST", "PUT", "PATCH"]:

            if is_path:

                async def endpoint(
                    request: Request,
                    path: str,
                    body: dict | None = Body(default=None),
                ):
                    return await proxy_request(
                        request,
                        service_name,
                        f"{upstream_prefix}/{path}",
                    )

            else:

                async def endpoint(
                    request: Request,
                    body: dict | None = Body(default=None),
                ):
                    return await proxy_request(
                        request,
                        service_name,
                        upstream_prefix,
                    )

        else:

            if is_path:

                async def endpoint(
                    request: Request,
                    path: str,
                ):
                    return await proxy_request(
                        request,
                        service_name,
                        f"{upstream_prefix}/{path}",
                    )

            else:

                async def endpoint(
                    request: Request,
                ):
                    return await proxy_request(
                        request,
                        service_name,
                        upstream_prefix,
                    )

        endpoint.__name__ = (
            f"{service_name}_{method.lower()}_"
            + ("routes" if is_path else "root")
        )

        return endpoint

    for method in HTTP_METHODS:

        # Маршрут без дополнительных параметров пути
        root_endpoint = make_endpoint(method, False)

        app.add_api_route(
            base_path,
            root_endpoint,
            methods=[method],
            name=root_endpoint.__name__,
            operation_id=root_endpoint.__name__,
        )

        # Маршрут с дополнительными параметрами пути
        path_endpoint = make_endpoint(method, True)

        app.add_api_route(
            f"{base_path}/{{path:path}}",
            path_endpoint,
            methods=[method],
            name=path_endpoint.__name__,
            operation_id=path_endpoint.__name__,
        )


# --------------------------------------------------
# Маршруты Catalog Service
# --------------------------------------------------

register_proxy_routes(
    base_path="/api/v1/products",
    service_name="catalog",
    upstream_prefix="api/v1/products",
)


# --------------------------------------------------
# Маршруты Inventory Service
# --------------------------------------------------

register_proxy_routes(
    base_path="/api/v1/stock",
    service_name="inventory",
    upstream_prefix="api/v1/stock",
)

register_proxy_routes(
    base_path="/api/v1/reservations",
    service_name="inventory",
    upstream_prefix="api/v1/reservations",
)


# --------------------------------------------------
# Маршруты Payment Service
# --------------------------------------------------

register_proxy_routes(
    base_path="/api/v1/payments",
    service_name="payment",
    upstream_prefix="api/v1/payments",
)


# --------------------------------------------------
# Маршруты Order Service
# --------------------------------------------------

register_proxy_routes(
    base_path="/api/v1/orders",
    service_name="order",
    upstream_prefix="api/v1/orders",
)


# --------------------------------------------------
# Проверка работоспособности Gateway
# --------------------------------------------------

@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "API Gateway",
    }
