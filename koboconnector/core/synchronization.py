"""Synchronisation d'une couche GeoPackage importée avec son formulaire Kobo.

Chaque entité garde ``kobo_id`` (clé unique), ``kc_hash`` (empreinte du contenu distant
lors de la dernière synchro) et ``kc_local_hash`` (empreinte des valeurs locales écrites
à ce moment-là). En recalculant ces deux empreintes on sait qui a changé :

=====================  =====================  ======================================
distant a changé ?     local a changé ?       décision
=====================  =====================  ======================================
non                    non                    rien
oui                    non                    mise à jour locale (perte de rien)
non                    oui                    modification locale à envoyer (option)
oui                    oui                    conflit : l'utilisateur tranche
absent du serveur      -                      signalé « supprimé côté Kobo », gardé
nouveau                -                      ajout
=====================  =====================  ======================================

Ce que l'API permet côté Kobo : modifier des champs d'une soumission existante
(``PATCH /api/v2/assets/{uid}/data/bulk/``). Elle ne permet pas de recréer la géométrie
d'un groupe répété ni de supprimer depuis ce plugin (refusé par principe). La
synchronisation « montante » se limite donc à la modification de valeurs simples.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

NEW, REMOTE_CHANGED, LOCAL_CHANGED, CONFLICT, DELETED_REMOTE, UNCHANGED = (
    "new", "remote_changed", "local_changed", "conflict", "deleted_remote", "unchanged")

# Résolutions possibles d'un conflit
KEEP_LOCAL, TAKE_REMOTE, PUSH_LOCAL = "keep_local", "take_remote", "push_local"


@dataclass
class LocalState:
    fid: int
    kobo_id: int
    stored_remote_hash: str
    stored_local_hash: str
    current_local_hash: str
    status: str = ""


@dataclass
class SyncPlan:
    new: List[int] = field(default_factory=list)                 # kobo_id
    remote_changed: List[int] = field(default_factory=list)
    local_changed: List[int] = field(default_factory=list)
    conflicts: List[int] = field(default_factory=list)
    deleted_remote: List[int] = field(default_factory=list)
    unchanged: List[int] = field(default_factory=list)
    duplicates_local: List[int] = field(default_factory=list)    # kobo_id présent plusieurs fois

    def counts(self) -> Dict[str, int]:
        return {NEW: len(self.new), REMOTE_CHANGED: len(self.remote_changed),
                LOCAL_CHANGED: len(self.local_changed), CONFLICT: len(self.conflicts),
                DELETED_REMOTE: len(self.deleted_remote), UNCHANGED: len(self.unchanged),
                "duplicates_local": len(self.duplicates_local)}

    @property
    def has_changes(self) -> bool:
        return any((self.new, self.remote_changed, self.local_changed, self.conflicts, self.deleted_remote))


def make_plan(remote_hashes: Dict[int, str], local: List[LocalState]) -> SyncPlan:
    """Compare l'état distant (kobo_id -> empreinte) et l'état local."""
    plan = SyncPlan()
    seen: Dict[int, LocalState] = {}
    for st in local:
        if st.kobo_id is None:
            continue
        if st.kobo_id in seen:
            plan.duplicates_local.append(st.kobo_id)
            continue
        seen[st.kobo_id] = st
    for kid, st in seen.items():
        remote = remote_hashes.get(kid)
        if remote is None:
            plan.deleted_remote.append(kid)
            continue
        r_changed = remote != st.stored_remote_hash
        l_changed = st.current_local_hash != st.stored_local_hash
        if r_changed and l_changed:
            plan.conflicts.append(kid)
        elif r_changed:
            plan.remote_changed.append(kid)
        elif l_changed:
            plan.local_changed.append(kid)
        else:
            plan.unchanged.append(kid)
    plan.new = sorted(k for k in remote_hashes if k not in seen)
    for lst in (plan.remote_changed, plan.local_changed, plan.conflicts, plan.deleted_remote, plan.unchanged):
        lst.sort()
    return plan


def changed_values(local_values: Dict[str, object], remote_values: Dict[str, object],
                   column_to_xpath: Dict[str, str], norm) -> Dict[str, str]:
    """Champs dont la valeur locale diffère de la valeur distante -> {xpath: texte}."""
    out = {}
    for col, xpath in column_to_xpath.items():
        lv, rv = norm(local_values.get(col)), norm(remote_values.get(col))
        if lv != rv:
            out[xpath] = lv
    return out


def scheduled_actions(plan: SyncPlan) -> Dict[str, List[int]]:
    """En synchronisation planifiée, seules les opérations sans perte sont appliquées
    d'office : ajout des nouvelles soumissions. Le reste attend l'utilisateur."""
    return {"insert": list(plan.new),
            "pending": plan.remote_changed + plan.local_changed + plan.conflicts + plan.deleted_remote}


def resolve(plan: SyncPlan, choices: Optional[Dict[int, str]] = None, push_local_changes: bool = False,
            apply_remote_changes: bool = True) -> Dict[str, List[int]]:
    """Traduit le plan et les choix de l'utilisateur en actions.

    - ``update_local`` : réécrire l'entité avec la version distante ;
    - ``push`` : envoyer les valeurs locales au serveur ;
    - ``insert`` : ajouter ;
    - ``flag_deleted`` : marquer sans supprimer ;
    - ``keep`` : ne rien faire (le conflit reste signalé)."""
    choices = choices or {}
    act = {"insert": list(plan.new), "update_local": [], "push": [], "flag_deleted": list(plan.deleted_remote),
           "keep": []}
    if apply_remote_changes:
        act["update_local"].extend(plan.remote_changed)
    else:
        act["keep"].extend(plan.remote_changed)
    (act["push"] if push_local_changes else act["keep"]).extend(plan.local_changed)
    for kid in plan.conflicts:
        c = choices.get(kid, KEEP_LOCAL)
        if c == TAKE_REMOTE:
            act["update_local"].append(kid)
        elif c == PUSH_LOCAL:
            act["push"].append(kid)
        else:
            act["keep"].append(kid)
    return act
