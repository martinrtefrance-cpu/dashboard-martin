"""
utils.py — Fonctions utilitaires de l'application RTE BDD Matériel
Gestion des données, des demandes et du module d'import MADU.
"""

import pandas as pd
import os
import shutil
import tempfile
from datetime import datetime

# ── Chemins des fichiers de données ──────────────────────────────────────────
DATA_PATH     = "data/BDD.xlsx"
REQUESTS_PATH = "data/demandes.xlsx"

# Colonnes date à parser dans la BDD principale
DATE_COLS = ["Première MADU projet", "MES PFM1"]

# Colonnes de la BDD dans l'ordre d'affichage
ALL_COLUMNS = [
    "CRPT", "Poste", "Nom de projet", "RUO", "Programme industrielle",
    "Sous-politique", "Etude tension haute", "Type de BIS", "Huile/Air",
    "Insonorisée", "Première MADU projet", "Première MEC projet",
    "MES PFM1", "Confiance Besoin", "Confiance MADU", "Affectation PLQF",
]

# Valeurs connues par colonne (aide à la saisie dans les formulaires)
COLUMN_OPTIONS = {
    "CRPT": ["Nantes", "Marseille", "Toulouse", "Nancy", "Lyon", "Paris", "Lille"],
    "Programme industrielle": ["SEPT", "POCC", "S3R", "LALS", "stock", "racco", "DPMI"],
    "Sous-politique": ["DR1", "R5C", "DR3", "RU5", "DR6", "DR1-accel", "DR1 rég"],
    "Etude tension haute": ["V1", "V2", "V3", "V3 Compléments"],
    "Type de BIS": ["245-95", "21-64", "63-30", "63-15", "245-200 Regl",
                    "90-30", "400-126", "420-300 reg"],
    "Huile/Air": ["huile", "air"],
    "Insonorisée": ["0", "1"],
    "Affectation PLQF": ["Siemens", "BEST", "GE", "HITACHI PSEM",
                         "Hitachi C", "Hitachi L", "TRENCH"],
}

# Colonnes attendues dans le fichier d'import MADU
MADU_IMPORT_COLS = ["nom de projet", "EOTP2", "date de MADU", "matériel"]

# Colonne de correspondance entre import MADU et BDD principale
MADU_KEY_BDD    = "RUO"           # colonne clé dans la BDD
MADU_KEY_IMPORT = "EOTP2"         # colonne clé dans le fichier import
MADU_DATE_BDD   = "Première MADU projet"  # colonne date MADU dans la BDD


# ══════════════════════════════════════════════════════════════════════════════
# CHARGEMENT / SAUVEGARDE BDD PRINCIPALE
# ══════════════════════════════════════════════════════════════════════════════

def load_data() -> pd.DataFrame:
    """Charge la BDD principale et parse les colonnes de dates."""
    df = pd.read_excel(DATA_PATH, dtype=str)
    for col in DATE_COLS:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
    df["__id__"] = range(len(df))
    return df


def _safe_save_excel(df: pd.DataFrame, target_path: str):
    """
    Écrit dans un fichier temporaire puis remplace l'original atomiquement.
    Évite le PermissionError quand le fichier est ouvert dans Excel.
    Si le remplacement échoue (fichier verrouillé), sauvegarde à côté
    sous _SAUVEGARDE.xlsx et lève une PermissionError explicite.
    """
    dir_name = os.path.dirname(os.path.abspath(target_path))
    fd, tmp_path = tempfile.mkstemp(suffix=".xlsx", dir=dir_name)
    os.close(fd)
    try:
        df.to_excel(tmp_path, index=False)
    except Exception as e:
        os.remove(tmp_path)
        raise RuntimeError(f"Impossible d'écrire le fichier temporaire : {e}") from e

    try:
        shutil.move(tmp_path, target_path)
    except PermissionError:
        fallback = target_path.replace(".xlsx", "_SAUVEGARDE.xlsx")
        shutil.move(tmp_path, fallback)
        raise PermissionError(
            f"Le fichier '{target_path}' est verrouillé (ouvert dans Excel ?).\n"
            f"Les données ont été sauvegardées dans '{fallback}'.\n"
            f"Fermez Excel et relancez l'opération, ou renommez manuellement ce fichier."
        )


def save_data(df: pd.DataFrame):
    """Sauvegarde la BDD principale (sans la colonne interne __id__)."""
    df_save = df.drop(columns=["__id__"], errors="ignore")
    _safe_save_excel(df_save, DATA_PATH)


# ══════════════════════════════════════════════════════════════════════════════
# GESTION DES DEMANDES (modification / suppression / ajout)
# ══════════════════════════════════════════════════════════════════════════════

def load_requests() -> pd.DataFrame:
    """Charge le fichier des demandes (créé automatiquement si absent)."""
    if not os.path.exists(REQUESTS_PATH):
        return pd.DataFrame(columns=[
            "id_demande", "type", "id_ligne", "details_ligne",
            "description", "date_demande", "statut",
        ])
    return pd.read_excel(REQUESTS_PATH, dtype=str)


def save_requests(df: pd.DataFrame):
    """Sauvegarde le fichier des demandes."""
    _safe_save_excel(df, REQUESTS_PATH)


def add_request(type_demande: str, id_ligne, details_ligne: str, description: str):
    """Ajoute une nouvelle demande en attente de validation."""
    df = load_requests()
    new_id = len(df) + 1
    new_row = {
        "id_demande":    str(new_id),
        "type":          type_demande,
        "id_ligne":      str(id_ligne),
        "details_ligne": details_ligne,
        "description":   description,
        "date_demande":  datetime.now().strftime("%Y-%m-%d %H:%M"),
        "statut":        "En attente",
    }
    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    save_requests(df)


def apply_modification(id_ligne: int, description: str, df_data: pd.DataFrame) -> pd.DataFrame:
    """
    Applique les modifications décrites au format 'Colonne: valeur'
    sur la ligne identifiée par id_ligne dans df_data.
    """
    for line in description.split("\n"):
        if ":" in line:
            col, val = line.split(":", 1)
            col, val = col.strip(), val.strip()
            if col in df_data.columns:
                df_data.loc[df_data["__id__"] == id_ligne, col] = val
    return df_data


def apply_addition(description: str, df_data: pd.DataFrame) -> pd.DataFrame:
    """
    Parse les lignes 'Colonne: valeur' et ajoute une nouvelle ligne à df_data.
    """
    new_row = {col: None for col in ALL_COLUMNS}
    for line in description.split("\n"):
        if ":" in line:
            col, val = line.split(":", 1)
            col, val = col.strip(), val.strip()
            if col in new_row:
                new_row[col] = val
    new_row["__id__"] = int(df_data["__id__"].max()) + 1 if len(df_data) > 0 else 0
    df_data = pd.concat([df_data, pd.DataFrame([new_row])], ignore_index=True)
    return df_data


# ══════════════════════════════════════════════════════════════════════════════
# MODULE IMPORT & COMPARAISON MADU
# ══════════════════════════════════════════════════════════════════════════════

def validate_madu_file(uploaded_file) -> tuple[pd.DataFrame | None, list[str]]:
    """
    Lit et valide le fichier Excel d'import MADU.

    Retourne :
        - (DataFrame nettoyé, []) si tout est OK
        - (None, [liste d'erreurs]) en cas de problème bloquant
    """
    errors = []

    # ── Lecture du fichier ────────────────────────────────────────────────────
    try:
        df = pd.read_excel(uploaded_file, dtype=str)
    except Exception as e:
        return None, [f"Impossible de lire le fichier Excel : {e}"]

    # ── Normalisation des noms de colonnes (minuscules, espaces) ─────────────
    df.columns = [c.strip().lower() for c in df.columns]
    expected   = [c.lower() for c in MADU_IMPORT_COLS]

    # ── Vérification des colonnes obligatoires ────────────────────────────────
    missing = [c for c in expected if c not in df.columns]
    if missing:
        return None, [
            f"Colonnes manquantes dans le fichier : {', '.join(missing)}. "
            f"Colonnes attendues : {', '.join(MADU_IMPORT_COLS)}."
        ]

    # ── Renommage vers les noms canoniques ────────────────────────────────────
    rename_map = {c.lower(): c for c in MADU_IMPORT_COLS}
    df = df.rename(columns=rename_map)

    # ── Vérification des lignes vides sur les colonnes clés ───────────────────
    key_col  = "EOTP2"
    date_col = "date de MADU"

    n_before = len(df)
    df = df.dropna(subset=[key_col])
    n_dropped_key = n_before - len(df)
    if n_dropped_key > 0:
        errors.append(
            f"⚠️ {n_dropped_key} ligne(s) ignorée(s) : colonne '{key_col}' vide."
        )

    # ── Nettoyage et parsing des dates ────────────────────────────────────────
    df[date_col] = df[date_col].astype(str).str.strip()
    df[date_col] = pd.to_datetime(df[date_col], dayfirst=True, errors="coerce")

    n_bad_dates = df[date_col].isna().sum()
    if n_bad_dates > 0:
        errors.append(
            f"⚠️ {n_bad_dates} date(s) non reconnue(s) dans '{date_col}' — "
            f"ces lignes seront exclues de la comparaison."
        )
        df = df.dropna(subset=[date_col])

    # ── Nettoyage de la colonne clé ───────────────────────────────────────────
    df["EOTP2"] = df["EOTP2"].astype(str).str.strip()

    # ── Vérification du contenu minimal ──────────────────────────────────────
    if df.empty:
        return None, ["Le fichier ne contient aucune ligne valide après nettoyage."]

    return df, errors


def compare_madu(df_import: pd.DataFrame, df_bdd: pd.DataFrame) -> pd.DataFrame:
    """
    Compare les dates de MADU importées avec celles de la BDD existante.

    Correspondance : EOTP2 (import) ↔ RUO (BDD)

    Retourne un DataFrame de comparaison avec les colonnes :
        EOTP2, nom de projet (import), Nom de projet (BDD),
        CRPT, Ancienne date MADU, Nouvelle date MADU,
        Écart (jours), Statut
    où Statut ∈ {"Avancée", "Retardée", "Inchangée", "Non trouvé dans la BDD"}
    """
    # ── Préparation de la BDD ─────────────────────────────────────────────────
    bdd = df_bdd[["__id__", MADU_KEY_BDD, "Nom de projet", "CRPT",
                  MADU_DATE_BDD]].copy()
    bdd[MADU_KEY_BDD] = bdd[MADU_KEY_BDD].astype(str).str.strip()

    # ── Merge sur la clé EOTP2 / RUO ─────────────────────────────────────────
    merged = df_import.merge(
        bdd,
        left_on="EOTP2",
        right_on=MADU_KEY_BDD,
        how="left",
    )

    # ── Calcul de l'écart ─────────────────────────────────────────────────────
    merged["Ancienne date MADU"] = pd.to_datetime(
        merged[MADU_DATE_BDD], errors="coerce"
    )
    merged["Nouvelle date MADU"] = pd.to_datetime(
        merged["date de MADU"], errors="coerce"
    )

    def _ecart(row):
        if pd.isna(row["Ancienne date MADU"]) or pd.isna(row["Nouvelle date MADU"]):
            return None
        return (row["Nouvelle date MADU"] - row["Ancienne date MADU"]).days

    merged["Écart (jours)"] = merged.apply(_ecart, axis=1)

    def _statut(row):
        if pd.isna(row[MADU_KEY_BDD]):        # pas de correspondance BDD
            return "Non trouvé dans la BDD"
        if pd.isna(row["Écart (jours)"]):
            return "Date manquante"
        e = row["Écart (jours)"]
        if e < 0:   return "Avancée"
        if e > 0:   return "Retardée"
        return "Inchangée"

    merged["Statut"] = merged.apply(_statut, axis=1)

    # ── Sélection et renommage des colonnes de sortie ─────────────────────────
    result = merged[[
        "EOTP2",
        "nom de projet",          # depuis le fichier import
        "Nom de projet",           # depuis la BDD
        "CRPT",
        "matériel",
        "Ancienne date MADU",
        "Nouvelle date MADU",
        "Écart (jours)",
        "Statut",
    ]].copy()

    result = result.rename(columns={
        "nom de projet": "Projet (import)",
        "Nom de projet": "Projet (BDD)",
        "matériel":      "Matériel",
    })

    return result


def get_madu_summary(df_compare: pd.DataFrame) -> dict:
    """
    Calcule les indicateurs de synthèse à partir du tableau de comparaison.

    Retourne un dict avec les clés :
        total, trouves, non_trouves, avancees, retardees, inchangees,
        ecart_moyen_jours, ecart_max_jours, ecart_min_jours
    """
    mask_found = df_compare["Statut"] != "Non trouvé dans la BDD"
    found      = df_compare[mask_found]
    ecarts     = found["Écart (jours)"].dropna()

    return {
        "total":            len(df_compare),
        "trouves":          mask_found.sum(),
        "non_trouves":      (~mask_found).sum(),
        "avancees":         (df_compare["Statut"] == "Avancée").sum(),
        "retardees":        (df_compare["Statut"] == "Retardée").sum(),
        "inchangees":       (df_compare["Statut"] == "Inchangée").sum(),
        "ecart_moyen_jours": round(ecarts.mean(), 1) if len(ecarts) else 0,
        "ecart_max_jours":   int(ecarts.max())       if len(ecarts) else 0,
        "ecart_min_jours":   int(ecarts.min())       if len(ecarts) else 0,
    }
