"""
smartmap_company_level.py
"""

import smartmapper
import sys
import logging
import datetime
import json
import get_derivable_unmapped as gdu

sys.path.append("/apps/vendor/Python/runtime/")


def smap(base_path, file_path, company_id, standalone=False, use_map_history=True, threshold=85, unmapped_qc=True, qc_config='Default_QC_Config', prev_mapped_cols=None, test=False):

    if not base_path.endswith('/'):
        base_path += '/'

    log_file_path = base_path + 'logs/smartmap_company_level.log'
    if standalone:
        log_file_path = log_file_path.replace('.log', '_standalone.log')

    # logging info
    logging.basicConfig(level=logging.INFO,
                        handlers=[
                            logging.FileHandler(log_file_path),
                            logging.StreamHandler()
                        ])

    logging.info("SMAP call at " + datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    logging.info("Python Version: " + str(sys.version))

    # Initialize smartmapper object
    SM = smartmapper.Smartmapper(base_path, company_id, use_map_history=use_map_history, threshold=threshold)

    logging.info("SMAP base path - " + base_path)

    # Load raw loan file
    logging.info("Raw file path - " + file_path)
    SM.load_file(file_path)

    # Run Smart-mapping
    try:
        response = SM.smartmap()

        if unmapped_qc:
            mapped_cols = [r['Predicted'] for r in response['response']]
            if type(prev_mapped_cols) == list:
                mapped_cols += prev_mapped_cols
            elif type(prev_mapped_cols) == str:
                mapped_cols += [s.strip().replace('\'', '') for s in prev_mapped_cols.split(',')]

            unmapped_qc_response = gdu.get_derivable_unmapped(mapped_cols, base_path, qc_config, test=test, return_str=False)
            response['unmapped_qc'] = unmapped_qc_response

        else:
            response['unmapped_qc'] = []

    except:
        logging.exception("Faced the following error during mapping")
        raise Exception(
            'File encoding is not recognized and the data map may not contain all values for mapping. '
            'Please review the file for special characters, or contact techsupport@riskspan.com'
        )

    # print mapping response if in DEV
    if 'LAKEDEV' in base_path or '/home/jryan' in base_path or 'LAKETEST' in base_path:
        header_map_pairs = [p['Name']+', '+p['Predicted'] for p in response['response']]
        header_map_pairs.sort()
        logging.info('## MAPPING RESULTS ##')
        for pair in header_map_pairs:
            logging.info(pair)
        if unmapped_qc:
            logging.info('## QC-Derivable Unmapped Columns Results ##')
            for unmapped_col in response['unmapped_qc']:
                unmapped_col_log = {
                    k:unmapped_col[k] for k in unmapped_col
                    if k not in ['backup_description', 'rs_id', 'rs_flat_name', 'rs_display_name']
                }
                logging.info(unmapped_col_log)

    return json.dumps(response, indent=4)


if __name__ == "__main__":
    global resultString
    resultString = ""

    try:
        resultString = smap(ETL_BASE_DIR, incomingQuery, companyID)
    except Exception as e:
        print(e)
