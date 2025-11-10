"""Provider search tool for agent.

Exposes contractor search functionality to the AI agent with structured
input/output schemas.
"""

from pydantic import BaseModel, Field

from app.services.contractor_service import ContractorService


class ProviderSearchInput(BaseModel):
    """Input schema for provider search tool."""
    
    specialization_id: str = Field(
        description="Specialization ID to filter contractors by"
    )
    area: str = Field(
        description="Location area to filter contractors by"
    )
    limit: int = Field(
        default=5,
        description="Maximum number of results to return"
    )
    trace_id: str = Field(
        description="Unique trace identifier for request"
    )
    session_id: str = Field(
        description="Session identifier"
    )


class ProviderResult(BaseModel):
    """Single provider result."""
    
    contractor_id: str
    name: str
    company_name: str | None
    hourly_rate: float
    rating: float
    address: str | None


class ProviderSearchOutput(BaseModel):
    """Output schema for provider search tool."""
    
    providers: list[ProviderResult]
    cached: bool = Field(
        description="Whether results were served from cache"
    )


class ProviderSearchTool:
    """Tool for searching contractors by specialization and area.
    
    Thin wrapper that delegates to ContractorService.
    
    Requirements: 1.1, 1.2
    """
    
    def __init__(self, contractor_service: ContractorService):
        """Initialize tool with service dependency.
        
        Args:
            contractor_service: Service for contractor operations
        """
        self.contractor_service = contractor_service
    
    async def execute(
        self,
        input: ProviderSearchInput
    ) -> ProviderSearchOutput:
        """Execute provider search.
        
        Args:
            input: Structured input with search parameters
            
        Returns:
            Structured output with provider list and cache status
        """
        result = await self.contractor_service.search_contractors(
            specialization_id=input.specialization_id,
            area=input.area,
            limit=input.limit,
            trace_id=input.trace_id,
            session_id=input.session_id
        )
        
        # Convert dict results to Pydantic models
        providers = [
            ProviderResult(**provider)
            for provider in result["providers"]
        ]
        
        return ProviderSearchOutput(
            providers=providers,
            cached=result["cached"]
        )
