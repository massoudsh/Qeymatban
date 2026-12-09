from pydantic import BaseModel, Field


class PropertyFeatures(BaseModel):
    """ویژگی‌های ورودی یک ملک برای ارزش‌گذاری (باید با FEATURE_COLUMNS همخوان باشد)."""

    area_sqm: float = Field(gt=0, le=5000)
    year_built: int = Field(ge=1300, le=1500)
    floor: int = Field(ge=-5, le=200)
    total_floors: int = Field(ge=1, le=200)
    rooms: int = Field(ge=0, le=30)
    has_parking: bool = False
    has_elevator: bool = False
    has_storage: bool = False
    renovated: bool = False
    light_score: int = Field(ge=1, le=5)
    view_score: int = Field(ge=1, le=5)
    access_score: int = Field(ge=1, le=5)
    # Optional: the model imputes and lowers confidence when absent.
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class ValuationRequest(PropertyFeatures):
    """اطلاعات ملک که از فرم ارزش‌گذاری وارد می‌شود."""

    neighborhood: str = Field(default="نامشخص", min_length=1, max_length=100)
    city: str = Field(default="تهران", max_length=100)
    title: str = Field(default="ملک جدید", max_length=200)


class ComparableAdjustment(BaseModel):
    feature: str
    from_value: float | str | bool | None = Field(default=None, alias="from")
    to_value: float | str | bool | None = Field(default=None, alias="to")
    delta: float

    model_config = {"populate_by_name": True}


class ComparableResult(BaseModel):
    id: str
    similarity: float
    rank: int | None = None
    neighborhood: str | None = None
    sold_price: float | None = None
    sold_date: str | None = None
    months_ago: int | None = None
    time_adjustment_factor: float | None = None
    adjusted_for_time: float | None = None
    grid_adjustment: float | None = None
    final_adjusted_price: float | None = None
    adjustments: list[ComparableAdjustment] = []


class RentalEstimate(BaseModel):
    monthly_rent: float
    annual_rent: float
    gross_yield: float | None = None
    model_family: str


class MarketContext(BaseModel):
    neighborhood: str
    sample_size: int
    median_price_per_sqm: float | None = None
    source: str
    measured_at: str


class ValuationResponse(BaseModel):
    # None when the confidence gate refuses to price the property.
    price_low: float | None = None
    price_mid: float | None = None
    price_high: float | None = None
    price_per_sqm: float | None = None
    confidence_level: float
    confidence_factors: dict[str, float] = {}
    supported: bool = True
    refusal_reasons: list[str] = []
    neighborhood_rows: int = 0
    imputed_features: list[str] = []
    model_version: str
    valuation_date: str | None = None
    feature_contributions: dict[str, float]
    comparables: list[ComparableResult]
    rental: RentalEstimate | None = None
    market_context: MarketContext
    valuation_id: str | None = None


class ModelStatusResponse(BaseModel):
    ready: bool
    model_version: str | None = None


class ModelVersionItem(BaseModel):
    version: str
    model_family: str
    trained_at: str
    training_rows: int
    validation_rows: int
    mae: float | None = None
    mape: float | None = None
    data_source: str
    dataset_sha256: str | None = None
    promoted: bool
    notes: str | None = None


class ModelVersionsResponse(BaseModel):
    current: str | None = None
    items: list[ModelVersionItem]
    # Signed improvement of the promoted version over the previous one, in MAPE
    # percentage points. Negative means the current model is better.
    mape_delta: float | None = None


class MarketSupplyResponse(BaseModel):
    neighborhood: str
    active_listings: int
    sales_last_12_months: int
    months_of_supply: float | None = None
    source: str


class ValuationHistoryItem(BaseModel):
    valuation_id: str
    property_id: str
    title: str
    neighborhood: str
    created_at: str
    price_low: float
    price_mid: float
    price_high: float
    confidence_level: float
    model_version: str


class ValuationHistoryResponse(BaseModel):
    items: list[ValuationHistoryItem]


class DashboardStatsResponse(BaseModel):
    total_valuations: int
    average_confidence: float | None = None
    last_30_days: int
    median_price_mid: float | None = None


class AccuracyDisclosure(BaseModel):
    """Published model accuracy, the way Zillow and HouseCanary report theirs."""

    evaluated_at: str
    model_version: str | None = None
    sample_size: int
    median_absolute_percentage_error: float | None = None
    mean_absolute_percentage_error: float | None = None
    within_10_percent: float | None = None
    within_15_percent: float | None = None
    hit_rate: float | None = None
    benchmark: str


class TrendPoint(BaseModel):
    month: str
    median_price_per_sqm: float
    sample_size: int


class NeighborhoodTrendResponse(BaseModel):
    neighborhood: str
    points: list[TrendPoint]
    change_percent: float | None = None
    source: str


class FeedbackCreate(BaseModel):
    reported_price: float = Field(gt=0)
    notes: str | None = Field(default=None, max_length=500)


class FeedbackResponse(BaseModel):
    valuation_id: str
    recorded_at: str
    reported_price: float
    model_error_percent: float | None = None


class ReviewRequestCreate(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class ReviewRequestItem(BaseModel):
    id: str
    valuation_id: str
    status: str
    created_at: str
    note: str | None = None


class ReviewRequestResponse(BaseModel):
    item: ReviewRequestItem


class ReviewRequestListResponse(BaseModel):
    items: list[ReviewRequestItem]
