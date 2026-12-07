# RN-09: toma unidades de cada tipo compatible en orden de preferencia.
# devuelve lo que se pudo tomar y cuantas unidades faltaron
def tomar_unidades(
    cantidad_pedida: int,
    tipos_compatibles: list[str],
    existencias: dict[str, int],
) -> tuple[list[tuple[str, int]], int]:
    asignacion = []
    faltan = cantidad_pedida

    for tipo in tipos_compatibles:
        if faltan == 0:
            break
        disponible = existencias.get(tipo, 0)
        tomar = min(disponible, faltan)
        if tomar > 0:
            asignacion.append((tipo, tomar))
            faltan -= tomar
    return asignacion, faltan


# RN-10: si no se completa la cantidad devuelve None, porque no hay aprobaciones parciales
def asignar_unidades(
    cantidad_pedida: int,
    tipos_compatibles: list[str],
    existencias: dict[str, int],
) -> list[tuple[str, int]] | None:
    asignacion, faltan = tomar_unidades(cantidad_pedida, tipos_compatibles, existencias)
    if faltan > 0:
        return None
    return asignacion


# RN-13: una solicitud Normal no puede usar la sangre que necesitan las urgentes pendientes.
# urgentes es una lista de (cantidad, tipos compatibles) en orden de llegada; a cada una se le
# aparta lo que haya (aunque no le alcance completa). Devuelve las existencias que quedan libres
def apartar_para_urgentes(
    existencias: dict[str, int],
    urgentes: list[tuple[int, list[str]]],
) -> dict[str, int]:
    libres = dict(existencias)
    for cantidad, compatibles in urgentes:
        asignacion, _ = tomar_unidades(cantidad, compatibles, libres)
        for tipo, tomadas in asignacion:
            libres[tipo] -= tomadas
    return libres
