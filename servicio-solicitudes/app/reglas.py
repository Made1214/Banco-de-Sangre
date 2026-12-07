"""Reglas de negocio del servicio de solicitudes (Tarea 2, sección 4)."""


def asignar_unidades(
    cantidad_pedida: int,
    tipos_compatibles: list[str],
    existencias: dict[str, int],
) -> list[tuple[str, int]] | None:
    """Reparte las unidades pedidas entre los tipos compatibles.

    - RN-09: se recorre la lista en orden de preferencia (mismo tipo primero, O- al final)
      y se toma de cada tipo lo que haya, hasta completar lo pedido.
    - RN-10: si entre todos los compatibles no alcanza, se devuelve None
      (no hay aprobaciones parciales).

    Ejemplo: receptor A+ pide 5; hay A+=2, A-=1, O+=0, O-=4
             -> [("A+", 2), ("A-", 1), ("O-", 2)]
    """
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
