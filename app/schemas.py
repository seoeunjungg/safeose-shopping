"""Versioned application payloads carried inside NLIP structured JSON."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: StrictBool
    maxTotalCents: StrictInt = Field(ge=1, le=100000)

class OrderArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    taskId: str = Field(min_length=1, max_length=100)
    offerId: str = Field(min_length=1, max_length=100)
    offerVersion: StrictInt = Field(ge=1)
    paymentAccount: str = Field(min_length=1, max_length=100)
    currency: Literal["USD"]
    approval: Approval
    idempotencyKey: str = Field(min_length=8, max_length=128)

class PlaceOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: Literal["1.0"]
    api: Literal["placeOrder"]
    arguments: OrderArguments

class GetTask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: Literal["1.0"]
    api: Literal["getTask"]
    taskId: str

class ListTasks(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: Literal["1.0"]
    api: Literal["listTasks"]

class DeclineOffers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: Literal["1.0"]
    api: Literal["declineOffers"]
    taskId: str

class ContinueShopping(BaseModel):
    model_config = ConfigDict(extra='forbid')
    schemaVersion: Literal['1.0']
    api: Literal['continueShopping']
    taskId: str = Field(min_length=1, max_length=100)
    expectedRevision: StrictInt = Field(ge=1)
    messageKey: str = Field(min_length=8, max_length=128)
    text: str = Field(min_length=1, max_length=1000)

class SearchCatalog(BaseModel):
    model_config = ConfigDict(extra='forbid')
    schemaVersion: Literal['1.0']
    api: Literal['searchCatalog']
    query: str = Field(default='', max_length=180)
    category: str | None = Field(default=None, max_length=80)
    offset: StrictInt = Field(default=0, ge=0, le=50000)
    limit: StrictInt = Field(default=20, ge=1, le=40)

class StartShopping(BaseModel):
    model_config = ConfigDict(extra='forbid')
    schemaVersion: Literal['1.0']
    api: Literal['startShopping']
    requestKey: str = Field(min_length=8, max_length=128)
    text: str = Field(min_length=1, max_length=1000)
