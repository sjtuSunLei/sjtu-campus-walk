from contextlib import asynccontextmanager
from pathlib import Path
import asyncio
import json
import logging
import os

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from .chat import ChatService
from .models import ChatRequest, ChatResponse
from .providers import LLMSettings, Provider, ProviderError, make_provider
from .knowledge.runtime import runtime_store
from .course_client import CourseClient
from .official_web import OfficialWebClient
from .water_client import WaterClient

LOG = logging.getLogger(__name__)


def create_app(provider: Provider | None = None, library_store_factory=runtime_store, course_client=None,
               water_client=None, official_web_client=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        load_dotenv(Path(__file__).parent / ".env", override=False)
        async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
            selected = provider if provider is not None else make_provider(LLMSettings.from_env(), client)
            courses = course_client if course_client is not None else CourseClient(
                os.getenv('COURSE_COMMUNITY_API_KEY', ''))
            water = water_client if water_client is not None else WaterClient(
                os.getenv('SHUIYUAN_COOKIE_T', ''),
                cookie_header=os.getenv('SHUIYUAN_COOKIE', ''))
            official_web = official_web_client if official_web_client is not None else OfficialWebClient()
            app.state.chat = ChatService(selected, library_store_factory=library_store_factory,
                                         course_client=courses, water_client=water,
                                         official_web_client=official_web)
            yield

    app = FastAPI(title="交大新生校园探索", lifespan=lifespan)

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "provider": app.state.chat.provider.name, "grounded": False}

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest):
        try:
            return await app.state.chat.chat(request)
        except ProviderError as error:
            raise HTTPException(status_code=502, detail=str(error)) from None
        except TimeoutError:
            raise HTTPException(status_code=504, detail="回复等待超时，请稍后重试。") from None
        except ValueError:
            raise HTTPException(status_code=409, detail="重试内容与原消息不一致，请重新发送。") from None
        except RuntimeError:
            raise HTTPException(status_code=503, detail="当前聊天较多，请稍后重试。") from None

    def event(name, data):
        return f'event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'

    @app.post("/api/chat/stream")
    async def chat_stream(request: ChatRequest):
        async def generate():
            yield event('stage', {'message': '正在想一想……'})
            try:
                result = await app.state.chat.chat(request)
            except ProviderError as error:
                yield event('error', {'message': str(error)})
                return
            except TimeoutError:
                yield event('error', {'message': '回复等待超时，请稍后重试。'})
                return
            except ValueError:
                yield event('error', {'message': '重试内容与原消息不一致，请重新发送。'})
                return
            except RuntimeError:
                yield event('error', {'message': '当前聊天较多，请稍后重试。'})
                return
            except Exception:
                LOG.exception('Chat stream failed')
                yield event('error', {'message': '这次回答没有整理好，请再试一次。'})
                return
            text = result.reply
            for index in range(0, len(text), 8):
                yield event('delta', {'text': text[index:index + 8]})
                await asyncio.sleep(0.015)
            yield event('done', result.model_dump(mode='json'))

        return StreamingResponse(
            generate(), media_type='text/event-stream',
            headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
        )

    return app


app = create_app()
