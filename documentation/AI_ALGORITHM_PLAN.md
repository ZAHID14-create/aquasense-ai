# AI Algorithm & Chatbot Architecture Plan — AquaSense AI (V2)

This document defines the **exact eight selected AI algorithms and techniques**, **SHAP explainability**, and the **dual-track Purification Chatbot architecture (RAG + supervised fine-tuning experiment)**. No models are trained in Phase 1.

---

## 1. The Updated Eight-Algorithm Architecture

> [!IMPORTANT]
> Only these **eight** algorithms are selected. Decision Tree and Isolation Forest are excluded. **SHAP** is used strictly as an explainability tool for tree-based ML models, not counted as a ninth algorithm.

### A. Water-Quality Reasoning
1. **Forward Chaining (Rule-Based Expert System)**
   - **Purpose**: Deterministic, auditable compliance evaluation of a selected water source across all **four intended water-use categories independently** (Drinking Water, Domestic Non-Drinking Use, Agricultural Irrigation, Aquatic Life), plus triggering contaminant-specific purification method rules.
   - **Required Inputs**: Normalized station measurements, verified structured thresholds parsed from `Karnataka_Water_Purification_Reference_Standards_Audited.csv` (keeping Acceptable vs. Permissible drinking limits distinct), and pH/temperature when evaluating free-ammonia speciation for CPCB Class D.
   - **Expected Outputs**: Per-category suitability status (`Safe / Acceptable`, `Permissible with Caution`, `Unsafe / Exceeds Limit`, `Insufficient Data`, or `Criteria not configured` for Domestic Non-Drinking), parameter-level exceedance ratios, and matched purification rules.
   - **Training Requirements**: None (knowledge-driven).
   - **Data Limitations**: Only parameters with verified numerical thresholds in the CSV can be evaluated; 22/90 parameters lack numeric drinking limits, 90/90 lack domestic limits, 63/90 lack irrigation limits, and 84/90 lack aquatic-life limits.

### B. Probabilistic and Historical Analysis
2. **Bayesian Network (`pgmpy`)**
   - **Purpose**: Probabilistic reasoning under missing measurements (e.g., inferring posterior risk of contamination or suitability when key parameters like `Fecal Coliform`, `Arsenic`, or `Nitrate` are unmeasured).
   - **Required Inputs**: Discretized water-quality parameters, `Water_Type`, `District`, and conditional probability tables (CPTs) learned from complete/near-complete subsets or domain priors.
   - **Expected Outputs**: Posterior probability distributions over contamination states and use-category risk with explicit uncertainty intervals.
   - **Training Requirements**: Parameter/structure learning on discretized historical records; cannot learn reliable CPTs for parameters with >95% missingness without pooling or expert priors.
   - **Data Limitations**: High missingness in 19/41 parameters and lack of sampling dates limit temporal CPTs.

3. **Case-Based Reasoning (CBR)**
   - **Purpose**: Retrieve and adapt historical water-source cases with similar hydrochemical profiles (`pH`, `EC`, `TDS`, `Chloride`, `Hardness`, `Alkalinity`, `Water_Type`) to support assessment and treatment analogy.
   - **Required Inputs**: Standardized feature vectors of core parameters, `Water_Type` filter, and similarity metric (weighted Gower/Euclidean distance handling missing values).
   - **Expected Outputs**: Top-$k$ most similar historical stations, similarity scores, and their known exceedances/recommended treatment trains.
   - **Training Requirements**: Case-base indexing (no gradient training); distance weights tuned on validated subsets.
   - **Data Limitations**: Sparse overlap on trace metals/microbial parameters across CGWB vs. CPCB stations.

### C. Purification Optimization
4. **Constraint Satisfaction (CSP)**
   - **Purpose**: Filter and assemble valid, compatible multi-stage purification trains (e.g., pre-filtration before disinfection when turbidity is high; avoiding incompatible chemical combinations) that satisfy target use constraints and site limitations.
   - **Required Inputs**: Exceeded contaminants from Forward Chaining, `Purification_Methods`, `Treatment_Conditions`, `Treatment_Notes_and_Limitations`, and user/site constraints (e.g., household vs. community scale).
   - **Expected Outputs**: Feasible set of valid treatment sequences and hard-constraint violation explanations.
   - **Training Requirements**: None (declarative constraint modeling).
   - **Data Limitations**: Qualitative `Treatment_Conditions` in the CSV must be carefully encoded into structured compatibility rules without inventing unverified dosages.

5. **Genetic Algorithm (GA)**
   - **Purpose**: Multi-objective optimization over feasible treatment trains (balancing contaminant-removal coverage, stage count/complexity, and relative operational trade-offs).
   - **Required Inputs**: Feasible treatment stages from CSP, contaminant exceedance severity, and **valid optimization inputs** (stage-efficiency/cost/penalty parameters).
   - **Expected Outputs**: Pareto-ranked candidate purification trains.
   - **Training Requirements**: Evolutionary search (population, crossover, mutation, fitness evaluation) at inference/planning time.
   - **Data Limitations**: **Depends on availability of valid optimization inputs.** Because the audited CSV explicitly omits universal dosages, contact times, and costs, GA can only optimize over verified qualitative/ordinal stage attributes unless validated engineering cost/efficiency tables are supplied in Phase 2+.

### D. Machine Learning (Experimental vs. Rule-Based Distinction)
> [!NOTE]
> All ML outputs must be clearly labeled in the UI as **experimental machine-learning predictions**, distinct from **rule-based regulatory assessments** (Forward Chaining).

6. **Random Forest (Scikit-learn) + SHAP**
   - **Purpose**: Supervised classification/regression on well-populated physicochemical features (e.g., predicting suitability tier or key parameter risk) with **SHAP** TreeExplainer for feature-level attribution.
   - **Required Inputs**: Imputed/preprocessed core feature matrix (e.g., `pH`, `EC`, `Chloride`, `Hardness`, `Alkalinity`, `Calcium`, `Magnesium`, `Sodium`, `Sulphate`, `TDS`) + **independent ground-truth labels** (not circularly derived from the exact same input features if claiming predictive generalization, or clearly documented as surrogate modeling of rule-based indices).
   - **Training Requirements**: Stratified train/test split, cross-validation, hyperparameter tuning.
   - **Data Limitations**: Severe district imbalance (`Yadgir` n=1, `Ramanagar` n=2) and missingness in trace/microbial columns.

7. **K-Means Clustering (Scikit-learn)**
   - **Purpose**: Unsupervised hydrochemical zoning/clustering of Karnataka water sources to discover regional water-quality regimes.
   - **Required Inputs**: Standardized core numerical parameters (e.g., major ions + `pH` + `EC`), evaluated separately or stratified by `Water_Type`.
   - **Expected Outputs**: Cluster assignments, centroids, silhouette/Davies-Bouldin scores, and cluster-level chemical profiles.
   - **Training Requirements**: Unsupervised fitting on complete-case or carefully imputed core-parameter subsets; no ground-truth labels required.
   - **Data Limitations**: Sensitive to unit anomalies (`EC` mS/cm vs µS/cm) and extreme outliers (`Arsenic`, `Uranium`).

8. **XGBoost + SHAP**
   - **Purpose**: Gradient-boosted decision trees handling native missingness (`NaN`) for high-accuracy experimental prediction, paired with **SHAP** for local/global explanations.
   - **Required Inputs**: Same preprocessed feature matrix + validated ground-truth labels.
   - **Training Requirements**: Cross-validation, early stopping, regularization to prevent overfitting on small/imbalanced classes.
   - **Data Limitations**: Requires independent ground-truth labels for genuine predictive tasks; cannot reliably learn on features with >95% missingness.

---

## 2. Purification Chatbot Architecture (RAG + Separate Fine-Tuning Experiment)

### 2.1 Production Knowledge Track: Retrieval-Augmented Generation (RAG)
- **Primary Knowledge Source**: `Karnataka_Water_Purification_Reference_Standards_Audited.csv` (90 parameter records).
- **Pipeline**:
  1. **Knowledge-Base Indexing**: Chunk each CSV row into structured semantic documents containing `Parameter`, `Parameter_Role`, all 4 use-category limits, `Purification_Substances`, `Purification_Methods`, `Treatment_Conditions`, `Treatment_Notes_and_Limitations`, and `Reference_Standard`.
  2. **Embeddings & Retrieval**: Dense vector embeddings + hybrid keyword/parameter-name matching to retrieve exact supporting rows.
  3. **Source-Specific Context Injection**: Inject the selected station's actual measured values and Forward Chaining exceedances into the prompt context.
  4. **Grounded Response**: Output contaminant identification, recommended substances/methods, limitations/safety warnings, and explicit citations to the retrieved CSV rows.
- **Dynamic Sync**: Re-indexed automatically whenever the purification CSV is updated.

### 2.2 Academic ML Track: Supervised Fine-Tuning / Training Experiment
Distinct from RAG retrieval, a separate **supervised training / fine-tuning experiment** will be conducted in a later phase using a **curated water-treatment Q&A dataset** derived from verified domain literature and the audited standards:
- **Data Split**: Curated Q&A pairs split into **training** and **validation** sets (stratified by contaminant/topic).
- **Model Selection**: Lightweight open-weights instruction/seq2seq model suitable for local academic reproducibility.
- **Tracked Metrics**: **Training loss**, **validation loss** per epoch, and held-out evaluation (e.g., ROUGE/BLEU/exact-factuality rubric against verified limits).
- **Model Versioning**: Saved checkpoints, tokenizer/config, and training-run metadata versioned independently of the RAG index.
