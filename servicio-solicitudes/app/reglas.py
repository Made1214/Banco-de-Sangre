# RN-09 y RN-10: toma unidades de cada tipo compatible en orden de preferencia.
# si no se completa la cantidad devuelve None, porque no hay aprobaciones parciales
def asignar_unidades(
    cantidad_pedida: int,
    tipos_compatibles: list[str],
    existencias: dict[str, int],
) -> list[tuple[str, int]] | None:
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

    if faltan > 0:
        return None
    return asignacion
