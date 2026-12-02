#!/usr/bin/env python3
"""Generates DHKI test data for the local headlights stack.

The output mimics the shapes of the real research-db Blaze (the BK bridgehead),
combining what the DHKI loader and TransFAIR put there today with the shape of
a DIC's onco bundle (e.g. bundle_onco.json):

  - bbmri Patients with their DKFZ_BK_ID and Consents with the
    dhki-consent-policies codings (patient_data 2-8, biomaterial 19-22,
    insurance_retro 11-13, insurance_pro 15-17)
  - Onkostar Primaerdiagnosen with ICD-O-3/Seitenlokalisation body sites and
    department Encounters with the hki-department "UMM/..." identifiers,
    including the loader's UTF-8-as-Latin-1 mojibake
  - LabCollector Specimens with SampleMaterialType codings and analyte texts
  - the E310 study resources: PRINCIPAL, PET/CT procedures with tracer
    MedicationAdministrations and the p.i. time, glucose and weight
    measurements attached through partOf
  - histology (LOINC 59847-4) and response (SNOMED 396432002) Observations
    focused on the diagnoses
  - the MII-KDS resources TransFAIR forwards: Diagnosen, OPS Prozeduren, lab
    Observations, Faelle, Vitalstatus
  - the MII oncology module a DIC bundle carries: Onko-Diagnosen, TNM,
    Verlauf, Fernmetastasen, Grading, Systemtherapie as MedicationStatements
    and as Procedures with oBDS therapy types

Every code system, profile and identifier scheme matches what the dhki
mapping in focus queries (src/site_protocol/mappings/dhki.yaml), so the
explorer shows meaningful distributions for every field.

The stack's expected.json pins the answers of the deterministic default
output; regenerate it whenever the generator's output changes.
"""

import argparse
import datetime
import hashlib
import json
import random
from pathlib import Path

# --- Code systems and ids, as the loader/TransFAIR write them ---

BK_SYSTEM = "DKFZ_BK_ID"
ICD10 = "http://fhir.de/CodeSystem/bfarm/icd-10-gm"
OPS = "http://fhir.de/CodeSystem/bfarm/ops"
ICDO3 = "urn:oid:2.16.840.1.113883.6.43.1"
SEITE_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/SeitenlokalisationCS"
GESAMT_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/GesamtbeurteilungTumorstatusCS"
VITAL_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/VitalstatusCS"
GRADING_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/GradingCS"
TNMT_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/TNMTCS"
TNMN_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/TNMNCS"
TNMM_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/TNMMCS"
FM_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/FMLokalisationCS"
JN_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/JNUCS"
SYST_CS = "http://dktk.dkfz.de/fhir/onco/core/CodeSystem/SYSTTherapieartCS"
THERAPIE_TYP_CS = (
    "https://www.medizininformatik-initiative.de/fhir/ext/modul-onko/"
    "CodeSystem/mii-cs-onko-therapie-typ"
)
SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
TRACER_CS = "https://hki-fhir.com/CodeSystem/DHKI.Tracertyp"
FORM_CS = "https://hki-fhir.com/CodeSystem/DHKI.E310"
CONSENT_POLICY_CS = (
    "http://localhost:42000/fhir/policySet/DhkiConsentPolicyCodeSystem-1.0.0"
)
SAMPLE_MATERIAL_CS = "https://fhir.bbmri.de/CodeSystem/SampleMaterialType"
BBMRI_PATIENT = "https://fhir.bbmri.de/StructureDefinition/Patient"
BBMRI_SPECIMEN = "https://fhir.bbmri.de/StructureDefinition/Specimen"
PRIMAERDIAGNOSE = "http://dktk.dkfz.de/fhir/StructureDefinition/onco-core-Condition-Primaerdiagnose"
FALL = "http://dktk.dkfz.de/fhir/StructureDefinition/onco-core-Encounter-Fall"
MII_DIAGNOSE = (
    "https://www.medizininformatik-initiative.de/fhir/core/modul-diagnose/"
    "StructureDefinition/Diagnose|2024.0.0"
)
MII_PROCEDURE = (
    "https://www.medizininformatik-initiative.de/fhir/core/modul-prozedur/"
    "StructureDefinition/Procedure|2024.0.0"
)
MII_OBSERVATION_LAB = (
    "https://www.medizininformatik-initiative.de/fhir/core/modul-labor/"
    "StructureDefinition/ObservationLab|1.0.7"
)
MII_ENCOUNTER = (
    "https://www.medizininformatik-initiative.de/fhir/core/modul-fall/"
    "StructureDefinition/KontaktGesundheitseinrichtung|2024.0.0"
)
MII_VITALSTATUS = (
    "https://www.medizininformatik-initiative.de/fhir/core/modul-person/"
    "StructureDefinition/Vitalstatus|2024.0.0"
)
MII_ONKO_DIAGNOSE = (
    "https://www.medizininformatik-initiative.de/fhir/ext/modul-onko/"
    "StructureDefinition/mii-pr-onko-diagnose"
)
STUDY_ID = "dhki-study-421dae3bc024b21"  # the loader derives it from the title PRINCIPAL
STUDY_TITLE = "PRINCIPAL"

# The loader wrote the clinics' "ü" as "Ã¼" (UTF-8 read as Latin-1); the dhki
# mapping replaces it back at query time, so the test data carries it too.
DEPARTMENTS = [
    "UMM/ 3. Medizinische Klinik/ TTZ",
    "UMM/ Klinik fÃ¼r Strahlentherapie und Radioonkologie",
    "UMM/ Klinik fÃ¼r Urologie",
    "UMM/ Radiologie und Nuklearmedizin",
]

# (ICD-10, ICD-O-3 topography) pairs. C34 dominates like in the PRINCIPAL
# cohort, the rest spreads over the catalogue's other entities.
PRIMARY_DIAGNOSES = [
    ("C34.1", "C34.1"), ("C34.2", "C34.2"), ("C34.3", "C34.3"),
    ("C34.8", "C34.8"), ("C34.9", "C34.9"),
    ("C45.0", "C45.0"), ("C45.1", "C45.1"), ("C45.2", "C45.2"),
    ("C50.4", "C50.4"), ("C50.8", "C50.8"),
    ("C22.0", "C22.0"), ("C22.1", "C22.1"),
    ("C61", "C61.9"), ("C64", "C64.9"), ("C67", "C67.9"),
    ("C16.9", "C16.9"), ("C18.7", "C18.7"), ("C20", "C20.9"),
    ("C25.0", "C25.0"), ("C25.3", "C25.3"),
    ("C43.5", "C43.59"), ("C44.5", "C44.59"), ("C53.9", "C53.9"),
    ("C56", "C56.9"), ("C71.9", "C71.9"), ("C73", "C73.9"),
    ("C83.3", "C83.3"), ("C85.1", "C85.1"), ("C92.0", "C92.00"),
    ("C07", "C07.9"), ("C15.3", "C15.3"), ("C77.2", "C77.2"),
    ("D43.9", "C71.9"), ("D35.2", "C75.1"), ("D48.5", "C47.9"),
]
COMORBIDITY_ICD = [
    "A04", "B00", "B95", "E03", "E11.20", "E78", "E86", "F32", "G47",
    "G62", "H25", "I10", "I25", "I48", "I63", "J18.9", "J44", "J84",
    "J95", "K56", "K92.0", "L89", "M54", "N13", "N18.4", "N39.0", "R06",
    "R52", "S06", "T81", "U07", "U50.0", "U69.04", "Z45", "Z86", "Z90",
    "Z92.2", "Z95.81", "C78.2", "C79.1",
]
MORPHOLOGIES = [
    "8140/3", "8140/6", "8260/3", "8312/3", "8500/3", "8046/3", "8070/3",
    "8720/3", "9440/3", "8240/3", "8575/3", "9383/1", "9394/1", "9421/1",
    "8720/1", "8890/3",
]
RESPONSES = ["V", "R", "T", "B", "K", "D", "P", "Y", "U", "X"]
OPS_CODES = [
    # real-data flavoured codes across the chapters the catalog groups
    "1-204.2", "1-207.0", "1-425.3", "1-620.0", "1-710", "3-200", "3-222",
    "3-225", "3-226", "3-820", "5-015.1", "5-035.2", "5-082.4", "5-425.11",
    "5-455.7", "5-470", "5-484.3", "5-513.1", "5-553.0", "5-604", "5-785.1",
    "5-839.6", "5-896.1", "6-001.H", "6-002.7", "6-009.3", "8-144.0",
    "8-522.9", "8-542.1", "8-543.3", "8-547.0", "8-701", "8-930", "9-984.6",
    "9-984.7",
]
THERAPIE_TYPES = ["OP", "CH", "IM", "RT", "NKT"]
TRACERS = ["FDG", "FAPI", "Zr-T"]
SIDES = ["LINKS", "RECHTS", "BEIDSEITIG", "MITTELLINIE", "TRIFFT NICHT ZU", "UNBEKANNT"]
# (SampleMaterialType, subtype texts for Specimen.type.text; empty = none)
SPECIMEN_TYPES = [
    ("Blood", ["PB - MCs", "PB - Serum", "PB - cf Plasma", ""]),
    ("DLA", ["DLA-Plasma", "Cytospins", ""]),
    ("Tumor Tissue", ["Organoid", "Pleura", "scRNA", ""]),
    ("Healthy Tissue", ["", ""]),
    ("Bronchoscopy", ["", ""]),
]
LAB_PANEL = [
    # (LOINC, display, unit, UCUM code, low, high)
    ("718-7", "Hemoglobin [Mass/volume] in Blood", "g/dl", "g/dl", 7, 16),
    ("26453-1", "Erythrocytes [#/volume] in Blood", "Mio/ul", "10*6/uL", 3.5, 5.9),
    ("26464-8", "Leukocytes [#/volume] in Blood", "/nl", "10*3/uL", 3, 11),
    ("20570-8", "Hematocrit [Volume Fraction] of Blood", "%", "%", 25, 50),
    ("30428-7", "MCV [Entitic volume] of Red Blood Cells", "fl", "fL", 70, 100),
    ("28539-5", "MCH [Entitic mass] of Red Blood Cells", "pg", "pg", 25, 34),
    ("28540-3", "MCHC [Mass/volume] of Red Blood Cells", "g/dl", "g/dL", 30, 36),
    ("2349-9", "Glucose [Mass/volume] in Serum or Plasma", "mg/dl", "mg/dl", 70, 220),
    ("6301-6", "Cholesterol [Mass/volume] in Serum or Plasma", "mg/dl", "mg/dl", 120, 280),
    ("67162-8", "Plateletcrit [Volume Fraction] of Blood", "%", "%", 0.1, 0.4),
    ("3173-2", "Bilirubin.total [Mass/volume] of Serum", "mg/dl", "mg/dL", 0.2, 2),
]
TNM_T = ["c0", "c1", "c1a", "c2", "c3", "c4a", "p0", "p1", "p2", "p3"]
TNM_N = ["c0", "c1", "c2", "c3", "p0", "p1", "p2"]
TNM_M = ["c0", "c1", "p0", "p1"]
FM_SITES = ["LUN", "OSS", "HEP", "CNS", "LYM", "PLE", "SKI"]
GRADINGS = ["G1", "G2", "G3", "G4"]
CONSENT_MODULES = {
    "patient_data": [2, 3, 4, 5, 6, 7, 8],
    "biomaterial": [19, 20, 21, 22],
    "insurance_retro": [11, 12, 13],
    "insurance_pro": [15, 16, 17],
}


def hex_id(rng, length=12):
    return hashlib.sha1(f"{rng.getrandbits(128)}".encode()).hexdigest()[:length]


def bk_id(rng):
    alphabet = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    return "".join(rng.choice(alphabet) for _ in range(8))


def put(resource):
    """A transaction entry that PUTs the resource under its own id."""
    return {
        "resource": resource,
        "request": {
            "method": "PUT",
            "url": f"{resource['resourceType']}/{resource['id']}",
        },
    }


def coding(system, code, display=None):
    c = {"system": system, "code": code}
    if display:
        c["display"] = display
    return c


def identifier(system, value):
    return {"system": system, "value": value}


def quantity(value, unit, ucum):
    return {"value": value, "unit": unit, "system": UCUM, "code": ucum}


def rand_date(rng, start_year, end_year=2026):
    """A random date in the given years. The end is a fixed calendar date, so
    the same seed always produces the same files regardless of today's date."""
    start = datetime.date(start_year, 1, 1).toordinal()
    end = datetime.date(end_year, 12, 28).toordinal()
    return datetime.date.fromordinal(rng.randint(start, end)).isoformat()


def bundle(entries):
    return {"resourceType": "Bundle", "type": "transaction", "entry": entries}


class PatientFixture:
    """Everything the DHKI pipelines generate for one patient."""

    def __init__(self, rng, bk):
        self.rng = rng
        self.bk = bk
        # A few very old patients, so the "90 and older" age bucket exists
        self.birth_date = f"{rng.randint(1933, 1990)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        # Mostly real genders; a few "U" like the TTP delivers (mapping -> unknown)
        self.gender = rng.choice(["male", "female", "female", "male", "U"])
        self.research_consent = rng.random() < 0.85
        self.biomaterial_consent = self.research_consent and rng.random() < 0.8
        self.primary = rng.choice(PRIMARY_DIAGNOSES)
        self.primary_date = rand_date(rng, 2021, 2026)
        self.departments = rng.sample(DEPARTMENTS, rng.randint(1, 2))
        self.study_included = self.research_consent and rng.random() < 0.7
        self.pets = (
            [rand_date(rng, 2022, 2026) for _ in range(rng.randint(1, 3))]
            if self.study_included and rng.random() < 0.8
            else []
        )
        self.deceased = rng.choices(
            [None, {"deceasedBoolean": True}, {"deceasedDateTime": rand_date(rng, 2025, 2026)}],
            weights=[80, 8, 12],
        )[0]

    def patient_resource(self):
        patient = {
            "resourceType": "Patient",
            "id": self.bk,
            "meta": {"profile": [BBMRI_PATIENT]},
            "identifier": [identifier(BK_SYSTEM, self.bk)],
            "gender": self.gender,
            "birthDate": self.birth_date,
        }
        patient.update(self.deceased or {})
        return patient

    def consent_resource(self):
        policies = []
        if self.research_consent:
            policies += CONSENT_MODULES["patient_data"]
            if self.biomaterial_consent:
                policies += CONSENT_MODULES["biomaterial"]
            if self.rng.random() < 0.85:
                policies += CONSENT_MODULES["insurance_retro"]
            if self.rng.random() < 0.85:
                policies += CONSENT_MODULES["insurance_pro"]
        if not policies:
            return None
        return {
            "resourceType": "Consent",
            "id": f"consent-{self.bk}",
            "status": "active",
            "scope": {"coding": [coding(
                "http://terminology.hl7.org/CodeSystem/consentscope",
                "patient-privacy",
            )]},
            "patient": {"reference": f"Patient/{self.bk}"},
            "provision": {
                "provision": [
                    {
                        "type": "permit",
                        "period": {"start": "2023-01-01", "end": "2030-01-01"},
                        "code": [{
                            "coding": [coding(CONSENT_POLICY_CS, f"dhki-consent-policies-{n}")]
                        }],
                    }
                    for n in policies
                ]
            },
        }

    def condition_resource(self):
        icd, topo = self.primary
        body_site_codings = [coding(ICDO3, topo)]
        if self.rng.random() < 0.7:
            body_site_codings.append(coding(SEITE_CS, self.rng.choice(SIDES)))
        return {
            "resourceType": "Condition",
            "id": f"{self.bk}-primary",
            "meta": {"profile": [PRIMAERDIAGNOSE]},
            "clinicalStatus": {"coding": [coding(
                "http://terminology.hl7.org/CodeSystem/condition-clinical", "active")]},
            "code": {"coding": [coding(ICD10, icd)]},
            "bodySite": [{"coding": body_site_codings}],
            "recordedDate": self.primary_date,
            "subject": {"reference": f"Patient/{self.bk}"},
        }

    def department_encounter_resources(self):
        out = []
        for i, department in enumerate(self.departments):
            out.append(
                {
                    "resourceType": "Encounter",
                    "id": f"{self.bk}-fall-{i}",
                    "meta": {"profile": [FALL]},
                    "identifier": [
                        identifier("http://dktk.dkfz.de/fhir/sid/hki-department", department)
                    ],
                    "status": "finished",
                    "class": coding(
                        "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                        "IMP",
                        "inpatient encounter",
                    ),
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "period": {"start": self.primary_date},
                }
            )
        return out

    def specimen_resources(self):
        if not self.biomaterial_consent:
            return []
        out = []
        for i in range(self.rng.randint(1, 4)):
            material, subtypes = self.rng.choice(SPECIMEN_TYPES)
            specimen_type = {"coding": [coding(SAMPLE_MATERIAL_CS, material)]}
            if subtype := self.rng.choice(subtypes):
                # The LabCollector analyte; the subtype stratifier reads type.text
                specimen_type["text"] = subtype
            out.append(
                {
                    "resourceType": "Specimen",
                    "id": f"spec-{self.bk}-{i}",
                    "meta": {"profile": [BBMRI_SPECIMEN]},
                    "type": specimen_type,
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "receivedTime": rand_date(self.rng, 2022, 2026),
                }
            )
        return out

    def e310_resources(self):
        """Study inclusion and the PET exams with their measurements."""
        out = []
        if not self.pets:
            return out
        out.append(
            {
                "resourceType": "ResearchStudy",
                "id": STUDY_ID,
                "title": STUDY_TITLE,
                "status": "active",
            }
        )
        out.append(
            {
                "resourceType": "ResearchSubject",
                "id": f"dhki-e310-{hex_id(self.rng)}",
                "study": {"reference": f"ResearchStudy/{STUDY_ID}"},
                # blaze 1.8 names the element individual, not subject
                "individual": {"reference": f"Patient/{self.bk}"},
                "status": "on-study",
            }
        )
        for pet_date in self.pets:
            pet_id = f"dhki-e310-{hex_id(self.rng)}"
            out.append(
                {
                    "resourceType": "Procedure",
                    "id": pet_id,
                    "status": "completed",
                    "category": {"coding": [coding(SNOMED, "103693007", "Diagnostic procedure")]},
                    "code": {"coding": [coding(
                        SNOMED, "450436003",
                        "Positron emission tomography with computed tomography")]},
                    "performedDateTime": pet_date,
                    "subject": {"reference": f"Patient/{self.bk}"},
                }
            )
            tracer = self.rng.choice(TRACERS)
            out.append(
                {
                    "resourceType": "MedicationAdministration",
                    "id": f"dhki-e310-{hex_id(self.rng)}",
                    "status": "completed",
                    "medicationCodeableConcept": {"coding": [coding(TRACER_CS, tracer)]},
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "partOf": [{"reference": f"Procedure/{pet_id}"}],
                    "effectiveDateTime": pet_date,
                    "dosage": {"dose": quantity(self.rng.randint(150, 400), "MBq", "MBq")},
                }
            )
            for system, code, display, unit, ucum, low, high in [
                (FORM_CS, "PostInjectionTime", "p.i. Zeit", "min", "min", 30, 120),
                (LOINC, "2339-0", "Glucose [Mass/volume] in Blood", "mg/dL", "mg/dL", 70, 220),
                (LOINC, "29463-7", "Body weight", "kg", "kg", 50, 120),
            ]:
                out.append(
                    {
                        "resourceType": "Observation",
                        "id": f"dhki-e310-{hex_id(self.rng)}",
                        "status": "final",
                        "code": {"coding": [coding(system, code, display)]},
                        "subject": {"reference": f"Patient/{self.bk}"},
                        "partOf": [{"reference": f"Procedure/{pet_id}"}],
                        "effectiveDateTime": pet_date,
                        "valueQuantity": quantity(
                            round(self.rng.uniform(low, high), 1), unit, ucum
                        ),
                    }
                )
        return out

    def histology_response_resources(self):
        """Histology (59847-4) and response (396432002) Observations focused on
        the primary diagnosis; the retrieves filter on those exact codes."""
        out = []
        condition_id = f"{self.bk}-primary"
        if self.rng.random() < 0.9:
            out.append(
                {
                    "resourceType": "Observation",
                    "id": f"morph-{self.bk}",
                    "status": "final",
                    "code": {"coding": [coding(
                        LOINC, "59847-4", "Histology [Type] in Cancer specimen")]},
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "focus": [{"reference": f"Condition/{condition_id}"}],
                    "effectiveDateTime": self.primary_date,
                    "valueCodeableConcept": {
                        "coding": [coding(ICDO3, self.rng.choice(MORPHOLOGIES))]
                    },
                }
            )
        if self.rng.random() < 0.8:
            out.append(
                {
                    "resourceType": "Observation",
                    "id": f"resp-{self.bk}",
                    "status": "final",
                    "code": {"coding": [coding(SNOMED, "396432002", "Tumor status")]},
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "focus": [{"reference": f"Condition/{condition_id}"}],
                    "effectiveDateTime": rand_date(self.rng, 2023, 2026),
                    "valueCodeableConcept": {
                        "coding": [coding(GESAMT_CS, self.rng.choice(RESPONSES))]
                    },
                }
            )
        return out

    def kds_condition_resources(self):
        out = []
        for _ in range(self.rng.randint(2, 12)):
            out.append(
                {
                    "resourceType": "Condition",
                    "id": hex_id(self.rng, 32),
                    "meta": {"profile": [MII_DIAGNOSE]},
                    "clinicalStatus": {"coding": [coding(
                        "http://terminology.hl7.org/CodeSystem/condition-clinical",
                        "active")]},
                    "code": {"coding": [coding(ICD10, self.rng.choice(COMORBIDITY_ICD))]},
                    "recordedDate": rand_date(self.rng, 2021, 2026),
                    "subject": {
                        "reference": f"Patient/{self.bk}",
                        "identifier": identifier(BK_SYSTEM, self.bk),
                    },
                }
            )
        return out

    def kds_procedure_resources(self):
        out = []
        for _ in range(self.rng.randint(1, 8)):
            out.append(
                {
                    "resourceType": "Procedure",
                    "id": hex_id(self.rng, 32),
                    "meta": {"profile": [MII_PROCEDURE]},
                    "status": "completed",
                    "code": {"coding": [coding(OPS, self.rng.choice(OPS_CODES))]},
                    "performedDateTime": rand_date(self.rng, 2021, 2026),
                    "subject": {
                        "reference": f"Patient/{self.bk}",
                        "identifier": identifier(BK_SYSTEM, self.bk),
                    },
                }
            )
        return out

    def kds_observation_resources(self):
        out = []
        for _ in range(self.rng.randint(3, 15)):
            loinc, display, unit, ucum, low, high = self.rng.choice(LAB_PANEL)
            out.append(
                {
                    "resourceType": "Observation",
                    "id": hex_id(self.rng, 32),
                    "meta": {"profile": [MII_OBSERVATION_LAB]},
                    "status": "final",
                    "category": [{"coding": [coding(
                        "http://terminology.hl7.org/CodeSystem/observation-category",
                        "laboratory",
                    )]}],
                    "code": {"coding": [coding(LOINC, loinc, display)]},
                    "subject": {
                        "reference": f"Patient/{self.bk}",
                        "identifier": identifier(BK_SYSTEM, self.bk),
                    },
                    "effectiveDateTime": rand_date(self.rng, 2021, 2026),
                    "valueQuantity": quantity(
                        round(self.rng.uniform(low, high), 1), unit, ucum
                    ),
                }
            )
        return out

    def kds_encounter_resource(self):
        start = rand_date(self.rng, 2021, 2026)
        return {
            "resourceType": "Encounter",
            "id": hex_id(self.rng, 32),
            "meta": {"profile": [MII_ENCOUNTER]},
            "status": "finished",
            "class": coding(
                "http://terminology.hl7.org/CodeSystem/v3-ActCode", "IMP",
                "inpatient encounter",
            ),
            "subject": {
                "reference": f"Patient/{self.bk}",
                "identifier": identifier(BK_SYSTEM, self.bk),
            },
            "period": {"start": start, "end": start},
        }

    def onco_resources(self):
        """The MII oncology module of a DIC bundle (bundle_onco.json shape)."""
        out = []
        condition_id = hex_id(self.rng, 32)
        icd, _ = self.primary
        out.append(
            {
                "resourceType": "Condition",
                "id": condition_id,
                "meta": {"profile": [MII_ONKO_DIAGNOSE]},
                "clinicalStatus": {"coding": [coding(
                    "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "recurrence")]},
                "code": {"coding": [coding(ICD10, icd)]},
                "recordedDate": self.primary_date,
                "subject": {
                    "reference": f"Patient/{self.bk}",
                    "identifier": identifier(BK_SYSTEM, self.bk),
                },
            }
        )
        tnm_components = []
        for loinc_code, display, cs, values in (
            ("21905-5", "T", TNMT_CS, TNM_T),
            ("21906-3", "N", TNMN_CS, TNM_N),
            ("21907-1", "M", TNMM_CS, TNM_M),
        ):
            tnm_components.append(
                {
                    "code": {"coding": [coding(LOINC, loinc_code, display)]},
                    "valueCodeableConcept": {"coding": [coding(cs, self.rng.choice(values))]},
                }
            )
        out.append(
            {
                "resourceType": "Observation",
                "id": hex_id(self.rng, 32),
                "status": "final",
                "code": {"coding": [coding(LOINC, "21908-9", "Stage group TNM")]},
                "subject": {"reference": f"Patient/{self.bk}"},
                "effectiveDateTime": self.primary_date,
                "component": tnm_components,
            }
        )
        for _ in range(2):
            out.append(
                {
                    "resourceType": "Observation",
                    "id": hex_id(self.rng, 32),
                    "status": "final",
                    "code": {"coding": [coding(LOINC, "21976-6",
                                               "Date of last contact")]},
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "effectiveDateTime": rand_date(self.rng, 2023, 2026),
                    "valueCodeableConcept": {
                        "coding": [coding(GESAMT_CS, self.rng.choice(RESPONSES))]
                    },
                }
            )
        if self.rng.random() < 0.5:
            out.append(
                {
                    "resourceType": "Observation",
                    "id": hex_id(self.rng, 32),
                    "status": "final",
                    "code": {"coding": [coding(LOINC, "21907-1",
                                               "Distant metastases present")]},
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "effectiveDateTime": rand_date(self.rng, 2022, 2026),
                    "valueCodeableConcept": {"coding": [coding(JN_CS, "JA")]},
                    "bodySite": {"coding": [coding(FM_CS, self.rng.choice(FM_SITES))]},
                }
            )
        out.append(
            {
                "resourceType": "Observation",
                "id": hex_id(self.rng, 32),
                "status": "final",
                "code": {"coding": [coding(LOINC, "59542-1", "Grading")]},
                "subject": {"reference": f"Patient/{self.bk}"},
                "effectiveDateTime": self.primary_date,
                "valueCodeableConcept": {
                    "coding": [coding(GRADING_CS, self.rng.choice(GRADINGS))]
                },
            }
        )
        for _ in range(self.rng.randint(0, 3)):
            out.append(
                {
                    "resourceType": "MedicationStatement",
                    "id": hex_id(self.rng, 32),
                    "status": "active",
                    "category": {"coding": [coding(SYST_CS, self.rng.choice(["CH", "IM", "ZS"]))]},
                    "medicationCodeableConcept": {"coding": [coding(
                        SNOMED, "41633001", "Antineoplastic agent")]},
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "effectivePeriod": {
                        "start": rand_date(self.rng, 2022, 2025),
                        "end": rand_date(self.rng, 2025, 2026),
                    },
                }
            )
        for therapie_typ in self.rng.sample(THERAPIE_TYPES, self.rng.randint(1, 3)):
            out.append(
                {
                    "resourceType": "Procedure",
                    "id": hex_id(self.rng, 32),
                    "meta": {"profile": [MII_PROCEDURE]},
                    "status": "completed",
                    "code": {"coding": [coding(THERAPIE_TYP_CS, therapie_typ)]},
                    "performedDateTime": rand_date(self.rng, 2022, 2026),
                    "subject": {"reference": f"Patient/{self.bk}"},
                }
            )
        if self.rng.random() < 0.7:
            out.append(
                {
                    "resourceType": "Observation",
                    "id": hex_id(self.rng, 32),
                    "meta": {"profile": [MII_VITALSTATUS]},
                    "status": "final",
                    "code": {"coding": [coding(LOINC, "75186-7", "Vital status")]},
                    "subject": {"reference": f"Patient/{self.bk}"},
                    "effectiveDateTime": rand_date(self.rng, 2025, 2026),
                    "valueCodeableConcept": {
                        "coding": [coding(VITAL_CS, self.rng.choice(["LE", "VB"]))]
                    },
                }
            )
        return out

    def entries(self):
        out = [put(self.patient_resource()), put(self.condition_resource())]
        out += [put(r) for r in self.department_encounter_resources()]
        out += [put(r) for r in self.specimen_resources()]
        out += [put(r) for r in self.e310_resources()]
        out += [put(r) for r in self.histology_response_resources()]
        out += [put(r) for r in self.kds_condition_resources()]
        out += [put(r) for r in self.kds_procedure_resources()]
        out += [put(r) for r in self.kds_observation_resources()]
        out += [put(self.kds_encounter_resource())]
        out += [put(r) for r in self.onco_resources()]
        if consent := self.consent_resource():
            out.append(put(consent))
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--patients", type=int, default=100)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "bundles",
                    help="where bundles/patient.json is written")
    args = ap.parse_args()

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    inputs = f"seed={args.seed} patients={args.patients}\n"
    marker = out_dir / ".inputs"
    output = out_dir / "patient.json"
    # Same inputs and an existing output: skip regenerating, so the stack
    # starts fast and the loader sees the same hash as on the last run.
    if output.exists() and marker.exists() and marker.read_text() == inputs:
        print(f"{output}: already generated for {inputs.strip()}")
        return

    rng = random.Random(args.seed)
    entries = []
    for _ in range(args.patients):
        entries += PatientFixture(rng, bk_id(rng)).entries()

    # Every patient with the study PUTs the same ResearchStudy; keep the first
    # entry per resource id so the bundle has no duplicate PUTs.
    unique, seen = [], set()
    for entry in entries:
        resource = entry["resource"]
        key = (resource["resourceType"], resource["id"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(entry)

    output.write_text(json.dumps(bundle(unique), indent=1) + "\n")
    marker.write_text(inputs)
    print(f"{output}: {len(unique)} resources for {args.patients} patients")


if __name__ == "__main__":
    main()
