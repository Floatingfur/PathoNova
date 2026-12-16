"""Exam categories for the optional site filter and BiomedCLIP prompts."""
SITES={
'心脏':('heart','concentric_hypertrophy eccentric_hypertrophy valvular_thrombus myocardial_infarction myocardial_abscess coronary_atherosclerosis acute_infective_endocarditis subacute_infective_endocarditis rheumatic_valvulitis mitral_stenosis mixed_mitral_disease'),
'血管':('blood vessel','venous_thrombus aortic_fatty_streak aortic_atherosclerosis cerebral_atherosclerosis'),
'肺及气管':('lung','chronic_lung_congestion hemorrhagic_pulmonary_infarct diphtheria lobar_pneumonia lobular_pneumonia lung_abscess bronchiectasis emphysema silicosis central_lung_carcinoma peripheral_lung_carcinoma primary_complex_miliary_tb miliary_pulmonary_tuberculosis focal_pulmonary_tb infiltrative_pulmonary_tb caseous_pneumonia tuberculoma fibrocavitary_tb'),
'肝胆':('liver','liver_steatosis chronic_liver_congestion acute_severe_hepatitis subacute_severe_hepatitis amebic_liver_abscess liver_abscess chronic_cholecystitis hepatocellular_carcinoma portal_cirrhosis postnecrotic_cirrhosis cirrhosis_with_cancer massive_liver_cancer multinodular_liver_cancer hepatic_hemangioma'),
'胃':('stomach','gastric_mucinous_carcinoma gastric_ulcerative_carcinoma gastric_polypoid_carcinoma linitis_plastica gastric_local_infiltrative_carcinoma chronic_gastric_ulcer'),
'食管':('esophagus','esophageal_medullary_carcinoma esophageal_fungating_carcinoma esophageal_ulcerative_carcinoma esophageal_carcinoma'),
'肠及阑尾':('intestine','acute_suppurative_appendicitis chronic_appendicitis gangrenous_appendicitis colonic_inflammatory_polyp colon_carcinoma ulcerative_intestinal_tb typhoid_swelling typhoid_ulcer bacillary_dysentery chronic_dysentery'),
'肾及尿路':('kidney','hydronephrosis renal_anemic_infarct renal_tuberculosis bladder_carcinoma renal_pelvis_carcinoma hypertensive_nephrosclerosis acute_proliferative_glomerulonephritis rapidly_progressive_glomerulonephritis chronic_glomerulonephritis acute_pyelonephritis chronic_pyelonephritis renal_cell_carcinoma'),
'脑及脑膜':('brain','hydrocephalus brain_abscess purulent_meningitis hypertensive_cerebral_hemorrhage brain_tb'),
'脾及淋巴':('lymph node','splenic_hyalinosis splenic_anemic_infarct chronic_tonsillitis lymph_node_metastatic_carcinoma lymphoma lymph_node_tb'),
'甲状腺':('thyroid gland','papillary_thyroid_carcinoma diffuse_colloid_goiter nodular_goiter graves_disease thyroid_adenoma hashimoto_thyroiditis medullary_thyroid_carcinoma'),
'子宫及胎盘':('uterus','uterine_leiomyoma uterine_hemangioma cervical_exophytic_cancer cervical_endophytic_cancer hydatidiform_mole choriocarcinoma endometrial_carcinoma'),
'卵巢':('ovary','ovarian_mucinous_cystadenoma ovarian_serous_cystadenoma ovarian_teratoma'),
'乳腺及外生殖器':('','invasive_breast_carcinoma penile_carcinoma vulvar_scc'),
'皮肤及软组织':('soft tissue','dry_gangrene granulation_tissue skin_scc fibroma lipoma melanoma'),
'骨':('bone','osteosarcoma giant_cell_tumor')}
SITE={k:zh for zh,(name,keys) in SITES.items() for k in keys.split()}
EN={k:v[0] for k,z in SITE.items() for v in [SITES[z]]}
EN.update(diphtheria='trachea',chronic_cholecystitis='gallbladder',bladder_carcinoma='urinary bladder',
          chronic_tonsillitis='tonsil',invasive_breast_carcinoma='breast',penile_carcinoma='penis',
          vulvar_scc='vulva',dry_gangrene='foot',skin_scc='skin',melanoma='skin')
for key in EN:
    if 'appendicitis' in key: EN[key]='appendix'
    if 'splenic_' in key: EN[key]='spleen'
def prompts(k):
    phrase=dict(skin_scc='squamous cell carcinoma of skin',vulvar_scc='vulvar squamous cell carcinoma',
                primary_complex_miliary_tb='primary complex and miliary pulmonary tuberculosis',
                splenic_hyalinosis='hyaline thickening of the splenic capsule',liver_steatosis='fatty liver disease',
                chronic_liver_congestion='chronic passive congestion, nutmeg liver',portal_cirrhosis='micronodular liver cirrhosis',
                postnecrotic_cirrhosis='macronodular liver cirrhosis',ovarian_teratoma='ovarian mature cystic teratoma',
                cirrhosis_with_cancer='hepatocellular carcinoma arising in cirrhosis',gastric_ulcerative_carcinoma='ulcerated gastric cancer',
                chronic_glomerulonephritis='chronic sclerosing glomerulonephritis',fibrocavitary_tb='chronic fibrocavitary pulmonary tuberculosis',
                lobar_pneumonia='lobar pneumonia in gray hepatization',concentric_hypertrophy='concentric left ventricular hypertrophy',
                eccentric_hypertrophy='eccentric left ventricular hypertrophy',mixed_mitral_disease='rheumatic mitral stenosis and regurgitation')
    lesion=phrase.get(k,k.replace('_',' ').replace(' tb',' tuberculosis'))
    return [f'Gross pathology of the {EN[k]} showing {lesion}.',f'Gross appearance of {lesion}.',f'A photograph of a resected {EN[k]} specimen with {lesion}.']
