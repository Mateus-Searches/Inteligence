"""Criação e acompanhamento de pesquisas (Seção 10).

POST registra a pesquisa e enfileira a tarefa; os workers executam de forma
assíncrona. (O executor de fila entra na Fase 6; aqui a pesquisa é persistida
e fica pendente para o worker.)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Search, Task
from app.models.enums import SearchStatus

router = APIRouter()


class SearchParams(BaseModel):
    ufs: list[str] = Field(default_factory=list)
    municipios: list[str] = Field(default_factory=list)
    cnae_prefixes: list[str] = Field(default_factory=list)
    segmento: str | None = None
    only_active: bool = True
    min_confidence: float | None = None
    min_commercial: float | None = None
    max_results: int | None = None


class SearchCreate(BaseModel):
    name: str
    params: SearchParams


class SearchOut(BaseModel):
    id: int
    name: str
    status: str
    params: dict

    class Config:
        from_attributes = True


@router.post("", response_model=SearchOut)
def create_search(body: SearchCreate, session: Session = Depends(get_session)) -> SearchOut:
    search = Search(name=body.name, params=body.params.model_dump(),
                    status=SearchStatus.pendente, max_results=body.params.max_results)
    session.add(search)
    session.flush()
    session.add(Task(search_id=search.id, kind="run_search",
                     payload=body.params.model_dump()))
    session.commit()
    return SearchOut.model_validate(search)


@router.get("", response_model=list[SearchOut])
def list_searches(session: Session = Depends(get_session)) -> list[SearchOut]:
    rows = session.scalars(select(Search).order_by(Search.id.desc()).limit(100)).all()
    return [SearchOut.model_validate(r) for r in rows]
