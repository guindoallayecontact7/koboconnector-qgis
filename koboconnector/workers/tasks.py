"""Exécution des opérations réseau et disque hors du fil principal (QgsTask).

``run_task`` lance une fonction ``work(task)`` dans le gestionnaire de tâches de QGIS. La
fonction peut appeler ``task.setProgress`` et tester ``task.isCanceled()``. Les rappels
``on_done(result)`` et ``on_error(exc)`` sont exécutés dans le fil principal (méthode
``finished`` de QgsTask), où l'on peut toucher à l'interface et au projet.
"""

import traceback
from typing import Callable, Optional

from qgis.core import QgsApplication, QgsTask

from ..utils.logger import log

_RUNNING = set()  # garde une référence Python tant que la tâche vit


class FunctionTask(QgsTask):
    def __init__(self, description: str, work: Callable, on_done: Optional[Callable] = None,
                 on_error: Optional[Callable] = None, cancelable: bool = True):
        flags = QgsTask.Flag.CanCancel if cancelable else QgsTask.Flags()
        super().__init__(description, flags)
        self._work = work
        self._on_done = on_done
        self._on_error = on_error
        self.result_value = None
        self.exception: Optional[BaseException] = None
        self.message_callback: Optional[Callable[[str], None]] = None

    def run(self) -> bool:
        try:
            self.result_value = self._work(self)
            return True
        except BaseException as exc:  # remonté dans finished()
            self.exception = exc
            log("error", f"{self.description()}: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
            return False

    def finished(self, ok: bool):
        _RUNNING.discard(self)
        try:
            if ok and self._on_done:
                self._on_done(self.result_value)
            elif not ok and self._on_error:
                from ..core.errors import CANCELLED, KoboError
                exc = self.exception or KoboError(CANCELLED)
                self._on_error(exc)
        except Exception:  # une erreur d'interface ne doit pas faire tomber QGIS
            log("error", traceback.format_exc())


def run_task(description: str, work: Callable, on_done: Optional[Callable] = None,
             on_error: Optional[Callable] = None, cancelable: bool = True,
             on_progress: Optional[Callable[[float], None]] = None) -> FunctionTask:
    task = FunctionTask(description, work, on_done, on_error, cancelable)
    if on_progress:
        task.progressChanged.connect(on_progress)
    _RUNNING.add(task)
    QgsApplication.taskManager().addTask(task)
    return task
