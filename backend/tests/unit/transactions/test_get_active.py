import uuid

from app.modules.transactions.application.get_active import GetActiveTransaction
from tests.unit.transactions.fakes import World


async def test_devuelve_el_movimiento_activo_del_usuario() -> None:
    w = World()
    tid = await w.create()
    found = await GetActiveTransaction(w.repo).execute(w.user, tid)
    assert found is not None and found.id == tid


async def test_ajeno_eliminado_o_inexistente_es_none() -> None:
    w = World()
    tid = await w.create()
    query = GetActiveTransaction(w.repo)
    assert await query.execute(uuid.uuid4(), tid) is None
    assert await query.execute(w.user, uuid.uuid4()) is None
    await w.delete.execute(w.user, tid)
    assert await query.execute(w.user, tid) is None
