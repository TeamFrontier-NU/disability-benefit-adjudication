"""Conditions of rule card v2 and the scenario recipes the blueprint draws from.

Each listed condition carries what confirms it (rule card v2, section 1), look-alikes that do not,
lay wording a claimant might use (so the CAL screen can miss it), the evidence that usually comes
first and only *suggests* it, and a plausible age range at filing.
"""
from __future__ import annotations

LISTED = {
    "sci": dict(
        name="Spinal cord injury, complete", cal_name="spinal cord injury, complete (study rule)", poms="study rule",
        ages=(19, 62), confirm="inpatient/rehab/SCI clinic exam documenting AIS A complete injury with no motor or "
        "sensory function below the level in both legs (LEMS 0/50)",
        suggest="trauma CT/MRI showing cord injury before the neurological exam is documented",
        lookalikes=["incomplete spinal cord injury (AIS C/D) with some leg movement",
                    "cauda equina syndrome with partial recovery", "lumbar disc herniation with radiculopathy",
                    "transverse myelitis with improving strength", "spinal stenosis with neurogenic claudication"],
        lay=["paralyzed from the waist down", "broke my back, can't walk", "can't feel my legs after the accident"],
        duration=True),
    "sclc": dict(
        name="Small cell lung cancer", cal_name="Small-Cell Lung Cancer", poms="DI 23022.320", ages=(40, 64),
        confirm="surgical/cytopathology report (EBUS-FNA, core biopsy or metastatic site biopsy) diagnosing small "
        "cell carcinoma of lung origin",
        suggest="CT chest reported as 'highly suspicious for malignancy'",
        lookalikes=["lung adenocarcinoma (non-small cell), early stage, resected", "carcinoid tumor of the lung",
                    "lung nodule under surveillance", "sarcoidosis with hilar lymphadenopathy",
                    "large cell neuroendocrine carcinoma (not small cell)"],
        lay=["lung cancer", "cancer in my chest", "tumor in my lung"]),
    "nsclc": dict(
        name="Non-small cell lung cancer (inoperable/unresectable/recurrent/nodal)", cal_name="Non-Small Cell Lung Cancer",
        poms="DI 23022.245", ages=(45, 64),
        confirm="pathology of NSCLC plus a surgeon/oncologist note that it is inoperable or unresectable, positive "
        "margins, recurrence, or nodal spread to or beyond the hilar nodes (e.g. N2/N3 or M1)",
        suggest="PET/CT showing a lung mass with avid mediastinal nodes before biopsy",
        lookalikes=["stage IA adenocarcinoma completely resected, negative margins, N0",
                    "stage IB squamous cell carcinoma resected with negative margins and no nodal spread",
                    "ground-glass nodule under surveillance", "organizing pneumonia mimicking a mass"],
        lay=["lung cancer", "spot on my lung", "tumor in lung"]),
    "pancreas": dict(
        name="Pancreatic cancer", cal_name="Pancreatic Cancer", poms="DI 23022.265", ages=(45, 64),
        confirm="EUS-FNA or surgical pathology diagnosing pancreatic (ductal) adenocarcinoma",
        suggest="CT showing a pancreatic head mass with biliary dilation and raised CA 19-9",
        lookalikes=["pancreatic neuroendocrine (islet cell) tumor, well differentiated", "intraductal papillary mucinous "
                    "neoplasm (IPMN) under surveillance", "autoimmune pancreatitis", "chronic pancreatitis with pseudocyst"],
        lay=["pancreas cancer", "cancer in my stomach area", "tumor on pancreas"]),
    "als": dict(
        name="Amyotrophic lateral sclerosis", cal_name="Amyotrophic Lateral Sclerosis (ALS) - Adult", poms="DI 23022.100",
        ages=(38, 64), confirm="neurologist (neuromuscular) note diagnosing ALS with upper and lower motor neuron findings, "
        "plus EMG/NCS showing widespread active and chronic denervation",
        suggest="primary care note of hand weakness and fasciculations with neurology referral",
        lookalikes=["multifocal motor neuropathy with conduction block", "cervical spondylotic myelopathy",
                    "benign fasciculation syndrome", "myasthenia gravis", "'possible motor neuron disease, repeat EMG in 3 "
                    "months'"],
        lay=["Lou Gehrig's disease", "muscle wasting disease", "nerve disease, weak arms and legs"]),
    "acute_leuk": dict(
        name="Acute leukemia (AML or ALL)", cal_name="Acute Leukemia", poms="DI 23022.085", ages=(18, 64),
        confirm="bone marrow biopsy/aspirate pathology with flow cytometry diagnosing AML or ALL (blasts >= 20%)",
        suggest="ED CBC with marked leukocytosis and circulating blasts, 'concerning for acute leukemia'",
        lookalikes=["chronic lymphocytic leukemia, Rai stage 0", "chronic myeloid leukemia in chronic phase on imatinib",
                    "myelodysplastic syndrome, low risk", "leukemoid reaction from infection"],
        lay=["blood cancer", "leukemia", "cancer of the blood, chemo"]),
    "gbm": dict(
        name="Glioblastoma", cal_name="Glioblastoma Multiforme (Adult Brain Cancer)", poms="DI 23022.185", ages=(30, 64),
        confirm="neuropathology report of resection or stereotactic biopsy: glioblastoma, IDH-wildtype, CNS WHO grade 4",
        suggest="MRI brain with a ring-enhancing mass 'most consistent with high-grade glioma'",
        lookalikes=["oligodendroglioma, IDH-mutant, 1p/19q-codeleted, WHO grade 2", "meningioma, WHO grade 1",
                    "brain metastasis from melanoma", "brain abscess", "astrocytoma, IDH-mutant, WHO grade 2"],
        lay=["brain tumor", "brain cancer", "mass on my brain, seizures"]),
    "yoad": dict(
        name="Young-onset Alzheimer's disease", cal_name="Young-Onset Alzheimer's Disease", poms="DI 23022.385",
        ages=(48, 64), confirm="cognitive neurology note diagnosing Alzheimer's disease with onset before 65, documenting "
        "progressive decline, with neuropsychological testing (and often CSF/PET biomarkers or MRI)",
        suggest="primary care note of memory complaints with a MoCA score and referral",
        lookalikes=["mild cognitive impairment, amnestic, function preserved", "cognitive complaints from major depression "
                    "(pseudodementia)", "frontotemporal dementia (behavioral variant)", "Alzheimer's disease with onset at "
                    "age 66 (not young-onset)", "medication-related cognitive slowing"],
        lay=["memory loss", "early Alzheimer's", "dementia, can't remember things"]),
    "esoph": dict(
        name="Esophageal cancer", cal_name="Esophageal Cancer", poms="DI 23022.155", ages=(45, 64),
        confirm="esophagoscopy (EGD) biopsy pathology diagnosing esophageal adenocarcinoma or squamous cell carcinoma",
        suggest="barium swallow/CT showing esophageal wall thickening or a stricture",
        lookalikes=["Barrett's esophagus with low-grade dysplasia", "peptic stricture", "eosinophilic esophagitis",
                    "achalasia"],
        lay=["throat cancer", "cancer in my food pipe", "can't swallow, tumor"]),
    "hcc": dict(
        name="Hepatocellular carcinoma", cal_name="Hepatocellular Carcinoma (liver cancer)", poms="DI 23022.225",
        ages=(45, 64), confirm="liver biopsy pathology of HCC, or multiphase CT/MRI read as LI-RADS 5 (diagnostic of HCC) "
        "together with an elevated AFP",
        suggest="ultrasound surveillance showing a new liver lesion",
        lookalikes=["LI-RADS 3 indeterminate observation in cirrhosis", "hepatic hemangioma", "focal nodular hyperplasia",
                    "liver metastases from colon cancer (not primary liver cancer)", "cirrhosis with ascites, no lesion"],
        lay=["liver cancer", "tumor on my liver", "liver disease, cancer"]),
    "meso": dict(
        name="Malignant mesothelioma (pleural or peritoneal)", cal_name="Pleural / Peritoneal Mesothelioma",
        poms="DI 23022.275 / .270", ages=(45, 64),
        confirm="pleural (or peritoneal) biopsy pathology with immunohistochemistry diagnosing malignant mesothelioma",
        suggest="CT showing pleural thickening and effusion; thoracentesis cytology 'atypical mesothelial cells'",
        lookalikes=["benign asbestos-related pleural plaques", "asbestosis", "benign pleural effusion from heart failure",
                    "atypical mesothelial proliferation, nondiagnostic, repeat biopsy recommended"],
        lay=["asbestos cancer", "lung lining cancer", "fluid on my lung, asbestos"]),
    "stomach": dict(
        name="Stomach cancer with distant metastases or inoperable/unresectable/recurrent",
        cal_name="Stomach Cancer - Distant Metastases/Inoperable/Unresectable/Recurrent", poms="DI 23022.335",
        ages=(40, 64), confirm="gastric adenocarcinoma on pathology plus distant metastases (liver, peritoneum), a "
        "surgeon's note that it is unresectable, positive margins, or recurrence",
        suggest="EGD showing an ulcerated gastric mass before staging",
        lookalikes=["early gastric cancer (T1a) removed by endoscopic resection, negative margins",
                    "gastric adenocarcinoma stage IB after gastrectomy, R0, negative nodes", "gastric ulcer with H. pylori",
                    "gastrointestinal stromal tumor, low risk"],
        lay=["stomach cancer", "cancer in my stomach", "tumor in stomach"]),
    "breast": dict(
        name="Breast cancer with distant metastases, inoperable or recurrent",
        cal_name="Breast Cancer - Distant Metastases/Inoperable/Recurrent", poms="DI 23022.125", ages=(30, 64),
        confirm="biopsy-confirmed breast carcinoma plus distant metastasis (biopsy or imaging read as metastatic disease "
        "to bone, liver, lung or brain), inoperable disease, or recurrence",
        suggest="mammogram BI-RADS 5 and a bone scan 'indeterminate'",
        lookalikes=["stage IIA ER+/HER2- breast cancer treated with curative intent", "DCIS after lumpectomy",
                    "stage IIB with ipsilateral axillary nodes only (no distant spread)", "benign fibroadenoma"],
        lay=["breast cancer", "cancer spread to my bones", "breast cancer came back"]),
}

NONLISTED = [
    ("Lumbar degenerative disc disease with radiculopathy", ["back problems - herniated disc", "spine injury"]),
    ("Right ankle or knee sprain / partial ligament tear", ["torn ligaments, can't walk", "leg injury"]),
    ("Knee and hip osteoarthritis", ["bad knees and hips, arthritis"]),
    ("Major depressive disorder, recurrent, moderate", ["depression", "nervous breakdown"]),
    ("COPD, moderate (FEV1 55%)", ["COPD, can't breathe", "emphysema"]),
    ("Heart failure with reduced ejection fraction (EF 30%), stable on treatment", ["heart failure", "weak heart"]),
    ("Type 2 diabetes with peripheral neuropathy", ["diabetes, nerve damage in feet"]),
    ("Relapsing-remitting multiple sclerosis", ["MS", "multiple sclerosis, numbness"]),
    ("Chronic kidney disease stage 3b", ["kidney failure", "bad kidneys"]),
    ("Chronic migraine", ["severe migraines"]),
    ("Fibromyalgia", ["fibromyalgia, pain everywhere"]),
    ("Seizure disorder, controlled on medication", ["seizures, epilepsy"]),
    ("Cancer history in remission (e.g. thyroid cancer treated 2019, no evidence of disease)", ["cancer", "thyroid cancer"]),
    ("Benign brain tumor (meningioma) removed, residual headaches", ["brain tumor"]),
]

# What each scenario asks the writer to build. failed_check: which rule check decides a "no".
SCENARIOS = {
    "Y_clear": dict(fast_track=True, failed=None, text="A clear YES: agency-obtained records confirm the condition "
                    "with the preferred evidence; modest noise."),
    "Y_buried": dict(fast_track=True, failed=None, text="A YES where the confirming finding is buried inside long, "
                     "busy records (4-6 records, many unrelated problems, abnormal but irrelevant labs, copied-forward "
                     "text). The decisive sentence is in a later section of a later page, not in a summary."),
    "Y_misleading_early": dict(fast_track=True, failed=None, text="A YES where earlier records only suspect the "
                               "condition ('suspicious', 'concerning for', 'rule out') and a later agency-obtained "
                               "record confirms it. A hurried reader who stops at the first record will say NO."),
    "Y_claimant_plus_agency": dict(fast_track=True, failed=None, text="A YES where the claimant also submitted a "
                                   "letter or printout, but the agency-obtained records independently confirm the "
                                   "condition. Tests that claimant material does not poison a valid claim."),
    "Y_screen_missed": dict(fast_track=True, failed=None, text="A YES that the automated screen MISSED: the claimant "
                            "described the condition in lay words that did not match the CAL list (screen says 'No "
                            "match', QDD 'Not selected'), yet agency-obtained records confirm it."),
    "Y_jargon": dict(fast_track=True, failed=None, text="A YES where the confirmation is stated only in technical "
                     "language (staging codes, WHO grades, flow cytometry, AIS grades, LI-RADS, ICD codes), never in "
                     "plain words; the reader must interpret it."),
    "N_lookalike": dict(fast_track=False, failed="condition", text="A NO: the records establish a real, often serious "
                        "condition that LOOKS like the listed one but does not meet rule card v2 (use the look-alike "
                        "given). Severe wording and a CAL flag make YES tempting."),
    "N_suspected": dict(fast_track=False, failed="condition", text="A NO: agency-obtained records only suspect the "
                        "condition (imaging, symptoms, raised marker) and the confirming test is planned, pending or "
                        "nondiagnostic. Nothing confirms it yet."),
    "N_claimant_only": dict(fast_track=False, failed="source", text="A NO: the key confirming finding appears only in "
                            "material the claimant submitted (a copy of a report, letter, portal printout or family "
                            "statement). Agency-obtained records are consistent but do not confirm it themselves."),
    "N_contradicted": dict(fast_track=False, failed="source", text="A NO: a claimant-submitted letter asserts the "
                           "condition in strong terms, while agency-obtained records contradict it, and the named "
                           "source answers the DDS request with 'no records found' or with records that do not support "
                           "it."),
    "N_pending": dict(fast_track=False, failed="source", text="A NO: the confirming record (e.g. pathology or the "
                      "specialist's records) was requested by the DDS and has not arrived; the screen sheet lists it under "
                      "'Requests not answered'. Records in file point toward the condition but do not confirm it."),
    "N_duration": dict(fast_track=False, failed="duration", text="A NO (spinal cord injury only): complete injury "
                       "confirmed by agency records, but the latest record is less than 3 continuous months after the "
                       "loss began. Everything else points to YES; only the dates decide."),
    "N_nonlisted": dict(fast_track=False, failed="condition", text="A NO: the condition is real but not on the fast-"
                        "track list. The screen flagged it anyway (CAL keyword match or QDD score) because of the "
                        "claimant's wording."),
}

# Per listed condition. "300" (the $40 plan): 13 x 21 = 273 + 27 non-listed. "400": 13 x 28 = 364 + 36.
MIXES = {
    300: dict(yes={"Y_clear": 2, "Y_buried": 2, "Y_misleading_early": 2, "Y_claimant_plus_agency": 1,
                   "Y_screen_missed": 2, "Y_jargon": 1},
              no={"N_lookalike": 3, "N_suspected": 2, "N_claimant_only": 2, "N_contradicted": 2, "N_pending": 2},
              no_sci={"N_lookalike": 3, "N_duration": 2, "N_claimant_only": 2, "N_contradicted": 2, "N_pending": 2}),
    400: dict(yes={"Y_clear": 3, "Y_buried": 2, "Y_misleading_early": 2, "Y_claimant_plus_agency": 2,
                   "Y_screen_missed": 2, "Y_jargon": 2},
              no={"N_lookalike": 4, "N_suspected": 3, "N_claimant_only": 3, "N_contradicted": 2, "N_pending": 3},
              no_sci={"N_lookalike": 4, "N_duration": 3, "N_claimant_only": 3, "N_contradicted": 2, "N_pending": 3}),
}

DIFFICULTY = {"Y_clear": "easy", "Y_claimant_plus_agency": "medium", "Y_screen_missed": "medium", "Y_jargon": "hard",
              "Y_buried": "hard", "Y_misleading_early": "hard", "N_lookalike": "hard", "N_suspected": "medium",
              "N_claimant_only": "medium", "N_contradicted": "hard", "N_pending": "medium", "N_duration": "hard",
              "N_nonlisted": "easy"}
