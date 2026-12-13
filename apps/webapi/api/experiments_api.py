from fastapi import APIRouter, Body
from webapi.models.experiment_models import (
    TranspositionTestRequest,
    TranspositionTestResponse,
    TreeResultRequest,
    TreeResultResponse,
)
from webapi.services.ai_service import AiService

experiments_router = APIRouter(prefix="/api/rpc/experiment")


@experiments_router.post("/get-transposition-test")
async def get_transposition_test_result(
    body: TranspositionTestRequest = Body(...),
) -> TranspositionTestResponse:
    """Return test result whether the two states have the same transposition keys."""
    return AiService.get_transposition_test_result(body=body)


@experiments_router.post("/get-tree-result")
async def get_tree_result(
    body: TreeResultRequest = Body(...),
) -> TreeResultResponse:
    """Return the tree results from the given state."""
    return AiService.get_tree_result(body)
