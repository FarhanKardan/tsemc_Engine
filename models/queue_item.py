from pydantic import BaseModel
from typing import Optional
from models.enums.queue_type import QueueTypeENUM
from models.enums.orderbook_type import OrderBookENUM


class QueueItemDataModel(BaseModel):
    id:str
    orderbook_type:OrderBookENUM



class QueueItemModel(BaseModel):
    instrument: str
    type: QueueTypeENUM
    data: Optional[QueueItemDataModel | dict] = None
    
    
