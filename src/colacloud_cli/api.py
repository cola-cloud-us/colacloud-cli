"""COLA Cloud API client wrapper."""

import contextlib
from typing import Any

import httpx

from colacloud_cli import __version__
from colacloud_cli.config import get_config


class APIError(Exception):
    """Exception raised for API errors."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        error_code: str | None = None,
        details: dict | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}

    def __str__(self) -> str:
        parts = [self.message]
        if self.status_code:
            parts.insert(0, f"[{self.status_code}]")
        if self.error_code:
            parts.insert(0, f"({self.error_code})")
        return " ".join(parts)


class AuthenticationError(APIError):
    """Exception raised for authentication errors."""

    pass


class RateLimitError(APIError):
    """Exception raised when rate limit is exceeded."""

    def __init__(
        self,
        message: str,
        retry_after: int | None = None,
        **kwargs,
    ):
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


def _search_page_params(
    page: int, per_page: int, cursor: str | None
) -> dict[str, str | int | float]:
    if cursor is not None:
        if page != 1 or cursor != cursor.strip():
            raise APIError("Use --cursor '' or the exact next cursor without --page.")
        return {"cursor": cursor, "per_page": per_page}
    if not 1 <= page <= 100:
        raise APIError("Use --page 1 through 100 or start with --cursor ''.")
    return {"page": page, "per_page": per_page}


class ColaCloudClient:
    """HTTP client for the COLA Cloud API."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
    ):
        """Initialize the API client.

        Args:
            api_key: API key for authentication. If not provided,
                    will be read from config.
            base_url: API base URL. If not provided, will use default.
            timeout: Request timeout in seconds.
        """
        config = get_config()
        self.api_key = api_key or config.get_api_key()
        self.base_url = (base_url or config.get_api_base_url()).rstrip("/")
        self.timeout = timeout

        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers=self._get_headers(),
        )

    def _get_headers(self) -> dict[str, str]:
        """Get request headers including authentication."""
        headers = {
            "Accept": "application/json",
            "User-Agent": f"colacloud-cli/{__version__}",
        }
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    def _handle_response(self, response: httpx.Response) -> dict[str, Any]:
        """Handle API response and raise appropriate exceptions.

        Args:
            response: HTTP response object.

        Returns:
            Parsed JSON response data.

        Raises:
            AuthenticationError: If authentication fails.
            RateLimitError: If rate limit is exceeded.
            APIError: For other API errors.
        """
        # Try to parse JSON response
        try:
            data = response.json()
        except (ValueError, httpx.DecodingError):
            data = {}

        # Handle successful responses
        if response.is_success:
            return data

        # Extract error information
        error_info = data.get("error", {})
        error_code = error_info.get("code", "unknown_error")
        error_message = error_info.get(
            "message", response.reason_phrase or "Unknown error"
        )
        error_details = error_info.get("details", {})

        # Handle specific error types
        if response.status_code == 401:
            raise AuthenticationError(
                error_message,
                status_code=response.status_code,
                error_code=error_code,
                details=error_details,
            )

        if response.status_code == 429:
            retry_after = None
            if "Retry-After" in response.headers:
                with contextlib.suppress(ValueError):
                    retry_after = int(response.headers["Retry-After"])

            raise RateLimitError(
                error_message,
                status_code=response.status_code,
                error_code=error_code,
                details=error_details,
                retry_after=retry_after,
            )

        raise APIError(
            error_message,
            status_code=response.status_code,
            error_code=error_code,
            details=error_details,
        )

    def _require_api_key(self) -> None:
        """Ensure API key is configured.

        Raises:
            AuthenticationError: If API key is not configured.
        """
        if not self.api_key:
            raise AuthenticationError(
                "API key not configured. Run 'cola config set-key' to set "
                "your API key, or set the COLACLOUD_API_KEY environment variable."
            )

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def __enter__(self) -> "ColaCloudClient":
        return self

    def __exit__(self, *args) -> None:
        self.close()

    # COLA endpoints

    def list_colas(
        self,
        query: str | None = None,
        product_type: str | None = None,
        category: str | None = None,
        derived_subcategory: str | None = None,
        origin: str | None = None,
        domestic_or_imported: str | None = None,
        status: str | None = None,
        brand_name: str | None = None,
        permit_number: str | None = None,
        barcode_value: str | None = None,
        approval_date_from: str | None = None,
        approval_date_to: str | None = None,
        abv_min: float | None = None,
        abv_max: float | None = None,
        volume_unit: str | None = None,
        volume_min: float | None = None,
        volume_max: float | None = None,
        container_type: str | None = None,
        sort: str | None = None,
        page: int = 1,
        per_page: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """Search and filter COLAs.

        Args:
            query: Text search query, including applicant/company names.
            product_type: Filter by one or more TTB product types.
            category: Filter by derived top-level category.
            derived_subcategory: Filter by derived category path prefix.
            origin: Filter by country/state.
            domestic_or_imported: Filter by domestic/imported origin.
            status: Filter by application status.
            brand_name: Filter by brand name (partial match).
            permit_number: Filter by exact permit number.
            barcode_value: Filter by exact main barcode value.
            approval_date_from: Filter by minimum approval date (YYYY-MM-DD).
            approval_date_to: Filter by maximum approval date (YYYY-MM-DD).
            abv_min: Filter by minimum ABV.
            abv_max: Filter by maximum ABV.
            volume_unit: Filter by volume unit. Required with volume_min/volume_max.
            volume_min: Filter by minimum package volume.
            volume_max: Filter by maximum package volume.
            container_type: Filter by one or more derived container types.
            sort: Sort order, such as approval_date_desc or relevance_desc.
            page: Page number, from 1 through 100.
            cursor: Empty string to start, or next_cursor to continue.
            per_page: Results per page (max 100).

        Returns:
            API response with data and pagination info.
        """
        self._require_api_key()

        params = _search_page_params(page, per_page, cursor)

        if query:
            params["q"] = query
        if product_type:
            params["product_type"] = product_type
        if category:
            params["category"] = category
        if derived_subcategory:
            params["derived_subcategory"] = derived_subcategory
        if origin:
            params["origin"] = origin
        if domestic_or_imported:
            params["domestic_or_imported"] = domestic_or_imported
        if status:
            params["status"] = status
        if brand_name:
            params["brand_name"] = brand_name
        if permit_number:
            params["permit_number"] = permit_number
        if barcode_value:
            params["barcode_value"] = barcode_value
        if approval_date_from:
            params["approval_date_from"] = approval_date_from
        if approval_date_to:
            params["approval_date_to"] = approval_date_to
        if abv_min is not None:
            params["abv_min"] = abv_min
        if abv_max is not None:
            params["abv_max"] = abv_max
        if volume_unit:
            params["volume_unit"] = volume_unit
        if volume_min is not None:
            params["volume_min"] = volume_min
        if volume_max is not None:
            params["volume_max"] = volume_max
        if container_type:
            params["container_type"] = container_type
        if sort:
            params["sort"] = sort

        response = self._client.get("/colas", params=params)
        return self._handle_response(response)

    def get_cola(self, ttb_id: str) -> dict[str, Any]:
        """Get a single COLA by TTB ID.

        Args:
            ttb_id: The TTB ID of the COLA.

        Returns:
            API response with COLA details.
        """
        self._require_api_key()

        response = self._client.get(f"/colas/{ttb_id}")
        return self._handle_response(response)

    # Permittee endpoints

    def list_permittees(
        self,
        query: str | None = None,
        state: str | None = None,
        is_active: bool | None = None,
        sort: str | None = None,
        page: int = 1,
        per_page: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """Search permittees.

        Args:
            query: Search by company name (partial match).
            state: Filter by state.
            is_active: Filter by active status.
            sort: Sort order, such as colas_desc or relevance_desc.
            page: Page number, from 1 through 100.
            cursor: Empty string to start, or next_cursor to continue.
            per_page: Results per page (max 100).

        Returns:
            API response with data and pagination info.
        """
        self._require_api_key()

        params = _search_page_params(page, per_page, cursor)

        if query:
            params["q"] = query
        if state:
            params["state"] = state.upper()
        if is_active is not None:
            params["is_active"] = "true" if is_active else "false"
        if sort:
            params["sort"] = sort

        response = self._client.get("/permittees", params=params)
        return self._handle_response(response)

    def get_permittee(self, permit_number: str) -> dict[str, Any]:
        """Get a single permittee by permit number.

        Args:
            permit_number: The permit number.

        Returns:
            API response with permittee details.
        """
        self._require_api_key()

        response = self._client.get(f"/permittees/{permit_number}")
        return self._handle_response(response)

    # Barcode endpoint

    def lookup_barcode(self, barcode_value: str) -> dict[str, Any]:
        """Look up COLAs by barcode.

        Args:
            barcode_value: The barcode value (UPC, EAN, etc.).

        Returns:
            API response with barcode info and associated COLAs.
        """
        self._require_api_key()

        response = self._client.get(f"/barcode/{barcode_value}")
        return self._handle_response(response)

    # Processing times endpoints

    def list_processing_times(
        self,
        commodity: str | None = None,
    ) -> dict[str, Any]:
        """Get COLA processing times.

        Args:
            commodity: Filter by commodity type.

        Returns:
            API response with processing times data.
        """
        self._require_api_key()

        params: dict[str, Any] = {}
        if commodity:
            params["commodity"] = commodity

        response = self._client.get("/processing-times", params=params)
        return self._handle_response(response)

    def list_formula_processing_times(
        self,
        formula_type: str | None = None,
        commodity: str | None = None,
    ) -> dict[str, Any]:
        """Get formula processing times.

        Args:
            formula_type: Filter by formula type.
            commodity: Filter by commodity type.

        Returns:
            API response with formula processing times data.
        """
        self._require_api_key()

        params: dict[str, Any] = {}
        if formula_type:
            params["formula_type"] = formula_type
        if commodity:
            params["commodity"] = commodity

        response = self._client.get("/processing-times/formula", params=params)
        return self._handle_response(response)

    def list_registration_processing_times(
        self,
        category: str | None = None,
        application_type: str | None = None,
    ) -> dict[str, Any]:
        """Get registration processing times.

        Args:
            category: Filter by category.
            application_type: Filter by application type.

        Returns:
            API response with registration processing times data.
        """
        self._require_api_key()

        params: dict[str, Any] = {}
        if category:
            params["category"] = category
        if application_type:
            params["application_type"] = application_type

        response = self._client.get("/processing-times/registration", params=params)
        return self._handle_response(response)

    # Production reports endpoint

    def list_production_reports(
        self,
        commodity: str | None = None,
        year: int | None = None,
        month: int | None = None,
        report_type: str | None = None,
        statistical_group: str | None = None,
        page: int = 1,
        per_page: int = 100,
    ) -> dict[str, Any]:
        """Get production reports.

        Args:
            commodity: Filter by commodity type.
            year: Filter by year.
            month: Filter by month.
            report_type: Filter by report type.
            statistical_group: Filter by statistical group.
            page: Page number.
            per_page: Results per page (max 100).

        Returns:
            API response with production reports data.
        """
        self._require_api_key()

        params: dict[str, Any] = {"page": page, "per_page": per_page}
        if commodity:
            params["commodity"] = commodity
        if year is not None:
            params["year"] = year
        if month is not None:
            params["month"] = month
        if report_type:
            params["report_type"] = report_type
        if statistical_group:
            params["statistical_group"] = statistical_group

        response = self._client.get("/production-reports", params=params)
        return self._handle_response(response)

    # AVA endpoints

    def list_avas(
        self,
        state: str | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        """List American Viticultural Areas (AVAs).

        Args:
            state: Filter by state.
            query: Search by name.

        Returns:
            API response with AVA data.
        """
        self._require_api_key()

        params: dict[str, Any] = {}
        if state:
            params["state"] = state
        if query:
            params["q"] = query

        response = self._client.get("/avas", params=params)
        return self._handle_response(response)

    def get_ava(self, ava_id: str) -> dict[str, Any]:
        """Get a single AVA by ID.

        Args:
            ava_id: The AVA identifier.

        Returns:
            API response with AVA details.
        """
        self._require_api_key()

        response = self._client.get(f"/avas/{ava_id}")
        return self._handle_response(response)

    # Usage endpoint

    def get_usage(self) -> dict[str, Any]:
        """Get current API usage statistics.

        Returns:
            API response with usage data.
        """
        self._require_api_key()

        response = self._client.get("/usage")
        return self._handle_response(response)


# Convenience function to get a client instance
def get_client(**kwargs) -> ColaCloudClient:
    """Get a ColaCloudClient instance.

    Args:
        **kwargs: Arguments to pass to ColaCloudClient constructor.

    Returns:
        ColaCloudClient instance.
    """
    return ColaCloudClient(**kwargs)
