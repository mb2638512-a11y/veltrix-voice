"""Payment-Provider Adapter Pattern for VELTRIX AI Prepaid Wallet.

Requirements satisfied:
- Pluggable gateway interface (`PaymentGatewayAdapter`) so Stripe, Checkout.com,
  PayPal, Paddle, Razorpay, or regional gateways can be swapped/enabled via
  configuration without hardcoding a single payment provider.
- Never accepts, logs, or stores raw card numbers (PAN), CVV/CVC, or expiry dates.
  Any payload containing raw card fields (`card_number`, `pan`, `cvv`, `cvc`) is
  immediately rejected with HTTP 400.
- Webhook signature verification using HMAC-SHA256 (`t=...,v1=...`).
"""

import hashlib
import hmac
import json
import os
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx
from fastapi import HTTPException

from api.constants import OSS_JWT_SECRET, UI_APP_URL
from api.veltrix.security import sign_webhook_payload, verify_webhook_signature

FORBIDDEN_CARD_KEYS = {
    "card_number",
    "cardnumber",
    "pan",
    "cvv",
    "cvc",
    "security_code",
    "exp_month",
    "exp_year",
    "raw_card",
}


def assert_no_raw_card_data(payload: Any) -> None:
    """Recursively reject any payload containing raw payment card details."""
    if isinstance(payload, dict):
        for k, v in payload.items():
            if str(k).strip().lower() in FORBIDDEN_CARD_KEYS:
                raise HTTPException(
                    status_code=400,
                    detail="Security policy violation: VELTRIX never accepts or stores raw card details. Use hosted checkout or gateway tokens.",
                )
            assert_no_raw_card_data(v)
    elif isinstance(payload, list):
        for item in payload:
            assert_no_raw_card_data(item)


@dataclass
class CheckoutSessionResult:
    gateway: str
    external_session_id: str
    checkout_url: Optional[str]
    instant_settled: bool
    payment_method_summary: str
    raw_metadata: Dict[str, Any]


@dataclass
class VerifiedWebhookEvent:
    event_type: str  # payment.succeeded | payment.failed | payment.disputed
    order_uuid: str
    external_session_id: str
    amount_millicents: int
    currency: str
    payment_method_summary: str


class PaymentGatewayAdapter(ABC):
    """Abstract adapter for wallet top-up gateways."""

    gateway_id: str
    display_name: str
    requires_credentials: list[str]

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def create_topup_session(
        self,
        *,
        order_uuid: str,
        organization_id: int,
        amount_usd: float,
        amount_millicents: int,
        currency: str,
        customer_email: Optional[str],
        return_url: str,
    ) -> CheckoutSessionResult: ...

    @abstractmethod
    def verify_and_parse_webhook(
        self, *, raw_body: bytes, signature_header: str
    ) -> VerifiedWebhookEvent: ...


class SandboxInstantGatewayAdapter(PaymentGatewayAdapter):
    """Audited Sandbox / Self-Hosted Test Gateway Adapter.

    Enabled only when `VELTRIX_ENABLE_SANDBOX_PAYMENTS` is true (default in
    `local`/`test` environments, disabled by default in `production` unless explicitly enabled).
    Simulates tokenized hosted checkout completion without handling any card PAN.
    """

    gateway_id = "sandbox_instant"
    display_name = "VELTRIX Sandbox Hosted Checkout (Dev/Test)"
    requires_credentials: list[str] = []

    def is_configured(self) -> bool:
        env = os.getenv("ENVIRONMENT", "local").lower()
        default_flag = "true" if env in {"local", "test", "development"} else "false"
        return os.getenv("VELTRIX_ENABLE_SANDBOX_PAYMENTS", default_flag).lower() == "true"

    def _webhook_secret(self) -> str:
        return os.getenv("VELTRIX_SANDBOX_WEBHOOK_SECRET") or f"sandbox_whsec_{OSS_JWT_SECRET}"

    async def create_topup_session(
        self,
        *,
        order_uuid: str,
        organization_id: int,
        amount_usd: float,
        amount_millicents: int,
        currency: str,
        customer_email: Optional[str],
        return_url: str,
    ) -> CheckoutSessionResult:
        if not self.is_configured():
            raise HTTPException(
                status_code=503,
                detail="Sandbox payment gateway is disabled in production.",
            )
        ext_id = f"sbx_sess_{uuid.uuid4().hex[:18]}"
        return CheckoutSessionResult(
            gateway=self.gateway_id,
            external_session_id=ext_id,
            checkout_url=f"{return_url}?order={order_uuid}&status=paid",
            instant_settled=True,
            payment_method_summary="sandbox_token •••• 4242",
            raw_metadata={"mode": "sandbox", "customer_email": customer_email},
        )

    def verify_and_parse_webhook(
        self, *, raw_body: bytes, signature_header: str
    ) -> VerifiedWebhookEvent:
        if not verify_webhook_signature(
            secret=self._webhook_secret(),
            signature_header=signature_header,
            raw_body=raw_body,
        ):
            raise HTTPException(status_code=401, detail="Invalid payment webhook signature")
        data = json.loads(raw_body.decode("utf-8"))
        return VerifiedWebhookEvent(
            event_type=data["event_type"],
            order_uuid=data["order_uuid"],
            external_session_id=data.get("external_session_id", ""),
            amount_millicents=int(data["amount_millicents"]),
            currency=data.get("currency", "USD"),
            payment_method_summary=data.get("payment_method_summary", "tokenized_card"),
        )


class StripeHostedCheckoutAdapter(PaymentGatewayAdapter):
    """Stripe Hosted Checkout Session Adapter via REST API (no raw card handling)."""

    gateway_id = "stripe"
    display_name = "Stripe Hosted Checkout"
    requires_credentials = ["STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"]

    def is_configured(self) -> bool:
        return bool(os.getenv("STRIPE_SECRET_KEY") and os.getenv("STRIPE_WEBHOOK_SECRET"))

    async def create_topup_session(
        self,
        *,
        order_uuid: str,
        organization_id: int,
        amount_usd: float,
        amount_millicents: int,
        currency: str,
        customer_email: Optional[str],
        return_url: str,
    ) -> CheckoutSessionResult:
        secret_key = os.getenv("STRIPE_SECRET_KEY")
        if not secret_key:
            raise HTTPException(
                status_code=503,
                detail="Stripe adapter is not configured. Set STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET.",
            )
        amount_cents = max(50, int(round(amount_usd * 100)))
        form_data = {
            "mode": "payment",
            "success_url": f"{return_url}?order={order_uuid}&status=success",
            "cancel_url": f"{return_url}?order={order_uuid}&status=cancelled",
            "client_reference_id": order_uuid,
            "metadata[order_uuid]": order_uuid,
            "metadata[organization_id]": str(organization_id),
            "metadata[amount_millicents]": str(amount_millicents),
            "line_items[0][price_data][currency]": currency.lower(),
            "line_items[0][price_data][unit_amount]": str(amount_cents),
            "line_items[0][price_data][product_data][name]": "VELTRIX AI Voice Wallet Credits",
            "line_items[0][quantity]": "1",
        }
        if customer_email:
            form_data["customer_email"] = customer_email

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.stripe.com/v1/checkout/sessions",
                data=form_data,
                auth=(secret_key, ""),
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=502,
                    detail=f"Stripe Checkout session creation failed ({resp.status_code})",
                )
            body = resp.json()
            return CheckoutSessionResult(
                gateway=self.gateway_id,
                external_session_id=body["id"],
                checkout_url=body.get("url"),
                instant_settled=False,
                payment_method_summary="stripe_hosted_checkout",
                raw_metadata={"stripe_session_id": body["id"]},
            )

    def verify_and_parse_webhook(
        self, *, raw_body: bytes, signature_header: str
    ) -> VerifiedWebhookEvent:
        secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
        if not verify_webhook_signature(
            secret=secret,
            signature_header=signature_header,
            raw_body=raw_body,
        ):
            raise HTTPException(status_code=401, detail="Invalid Stripe webhook signature")
        event = json.loads(raw_body.decode("utf-8"))
        etype = event.get("type", "")
        obj = (event.get("data") or {}).get("object") or {}
        meta = obj.get("metadata") or {}
        order_uuid = meta.get("order_uuid") or obj.get("client_reference_id") or ""
        amount_millicents = int(
            meta.get("amount_millicents") or int(obj.get("amount_total", 0)) * 1000
        )
        mapped = "payment.succeeded"
        if "dispute" in etype:
            mapped = "payment.disputed"
        elif "failed" in etype or "expired" in etype:
            mapped = "payment.failed"
        return VerifiedWebhookEvent(
            event_type=mapped,
            order_uuid=order_uuid,
            external_session_id=obj.get("id", ""),
            amount_millicents=amount_millicents,
            currency=str(obj.get("currency", "usd")).upper(),
            payment_method_summary="stripe_hosted_card",
        )


class GenericHmacCheckoutAdapter(PaymentGatewayAdapter):
    """Generic Hosted Payment Redirect + HMAC Webhook Adapter (for regional gateways: Paddle, Paystack, Razorpay, SSLCommerz, etc.)."""

    gateway_id = "custom_hmac"
    display_name = "External Hosted Payment Gateway (HMAC Webhook)"
    requires_credentials = ["VELTRIX_CUSTOM_PAYMENT_CHECKOUT_URL", "VELTRIX_CUSTOM_PAYMENT_WEBHOOK_SECRET"]

    def is_configured(self) -> bool:
        return bool(
            os.getenv("VELTRIX_CUSTOM_PAYMENT_CHECKOUT_URL")
            and os.getenv("VELTRIX_CUSTOM_PAYMENT_WEBHOOK_SECRET")
        )

    async def create_topup_session(
        self,
        *,
        order_uuid: str,
        organization_id: int,
        amount_usd: float,
        amount_millicents: int,
        currency: str,
        customer_email: Optional[str],
        return_url: str,
    ) -> CheckoutSessionResult:
        base_url = os.getenv("VELTRIX_CUSTOM_PAYMENT_CHECKOUT_URL")
        secret = os.getenv("VELTRIX_CUSTOM_PAYMENT_WEBHOOK_SECRET")
        if not base_url or not secret:
            raise HTTPException(
                status_code=503,
                detail="Custom HMAC payment gateway is not configured.",
            )
        ts = int(time.time())
        token_payload = f"{order_uuid}:{amount_millicents}:{currency}:{ts}"
        sig = hmac.new(secret.encode(), token_payload.encode(), hashlib.sha256).hexdigest()
        ext_id = f"ext_{order_uuid}"
        checkout_url = (
            f"{base_url}?order_uuid={order_uuid}&amount={amount_usd:.2f}"
            f"&currency={currency}&ts={ts}&sig={sig}"
        )
        return CheckoutSessionResult(
            gateway=self.gateway_id,
            external_session_id=ext_id,
            checkout_url=checkout_url,
            instant_settled=False,
            payment_method_summary="hosted_gateway",
            raw_metadata={"checkout_base": base_url},
        )

    def verify_and_parse_webhook(
        self, *, raw_body: bytes, signature_header: str
    ) -> VerifiedWebhookEvent:
        secret = os.getenv("VELTRIX_CUSTOM_PAYMENT_WEBHOOK_SECRET", "")
        if not verify_webhook_signature(
            secret=secret,
            signature_header=signature_header,
            raw_body=raw_body,
        ):
            raise HTTPException(status_code=401, detail="Invalid gateway webhook signature")
        body = json.loads(raw_body.decode("utf-8"))
        return VerifiedWebhookEvent(
            event_type=body["event_type"],
            order_uuid=body["order_uuid"],
            external_session_id=body.get("external_session_id", ""),
            amount_millicents=int(body["amount_millicents"]),
            currency=body.get("currency", "USD"),
            payment_method_summary=body.get("payment_method_summary", "hosted_gateway"),
        )


GATEWAY_REGISTRY: Dict[str, PaymentGatewayAdapter] = {
    "sandbox_instant": SandboxInstantGatewayAdapter(),
    "stripe": StripeHostedCheckoutAdapter(),
    "custom_hmac": GenericHmacCheckoutAdapter(),
}


def list_payment_gateways() -> list[dict[str, Any]]:
    return [
        {
            "id": gw.gateway_id,
            "name": gw.display_name,
            "configured": gw.is_configured(),
            "requires_credentials": gw.requires_credentials,
        }
        for gw in GATEWAY_REGISTRY.values()
    ]


def get_payment_gateway(gateway_id: Optional[str] = None) -> PaymentGatewayAdapter:
    if gateway_id:
        gw = GATEWAY_REGISTRY.get(gateway_id)
        if not gw:
            raise HTTPException(status_code=400, detail=f"Unsupported payment gateway: {gateway_id}")
        if not gw.is_configured():
            raise HTTPException(
                status_code=503,
                detail=f"Payment gateway '{gw.display_name}' requires credentials: {', '.join(gw.requires_credentials)}",
            )
        return gw

    # Auto-select configured gateway: prefer stripe -> custom_hmac -> sandbox_instant
    for preferred in ("stripe", "custom_hmac", "sandbox_instant"):
        gw = GATEWAY_REGISTRY[preferred]
        if gw.is_configured():
            return gw

    raise HTTPException(
        status_code=503,
        detail="No payment gateway is currently configured. Set STRIPE_SECRET_KEY or enable VELTRIX_ENABLE_SANDBOX_PAYMENTS.",
    )
