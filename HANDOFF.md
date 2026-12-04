# HANDOFF.md — Estado de relevo multiagente

- **Último checkpoint:** Inicialización de proyecto (Fase 0)
- **Rama activa:** `develop`
- **Tarea actual:** Completar Fase 0 (commit inicial y push) y comenzar Fase 1 (motor financiero).
- **Siguiente tarea prioritaria:** Implementar `src/cost_lite/domain/` y pruebas financieras obligatorias (Casos 1, 2, 3 y casos límite).

## Archivos relevantes
- `AGENTS.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`
- `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`

## Pruebas realizadas
- Ninguna aún (estructura recién creada).

## Errores o alertas pendientes
- **Alerta de privacidad de GitHub**: `https://github.com/Monttgrell/la-materia-cost-lite` respondió HTTP 200 sin autenticación (repositorio actualmente público). Mantener estrictamente libre de datos empresariales reales hasta que el dueño lo cambie a privado.

## Comandos para continuar
```powershell
git status
.venv\Scripts\pytest.exe
.venv\Scripts\ruff.exe check src tests
```
