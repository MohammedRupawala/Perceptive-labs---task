# This is the type file where we define the request and response bodies.

from typing import Optional

from pydantic import BaseModel, Field


class RequestBody(BaseModel):
    use_ai: bool = False


class InvoiceItem(BaseModel):
    name: Optional[str] = None
    price: Optional[float] = None
    quantity: Optional[float] = None
    gst: Optional[float] = None


class ResponseBody(BaseModel):
    client_name: Optional[str] = None
    items: list[InvoiceItem] = Field(default_factory=list)
    total_gst: Optional[float] = None
    used_ai: bool = False
    source: str
    message: Optional[str] = None


