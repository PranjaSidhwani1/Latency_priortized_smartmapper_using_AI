import pandas as pd
import json
import re
import os

import MySQLdb as MySQL

INVALID_BACKUPS = ['Constant', 'ColumnSummary', 'CohortSummary', 'GroupBySummary', 'PublicDataSummary']
FIELD_PATTERN = r'\{[^{}]+\}'


def get_config_creds(base_path, test=False):
    with open(os.path.join(base_path, 'support', 'centralized_config_creds.json'), 'r') as f:
        creds = json.loads(f.read())
    if test:
        creds = creds['TEST_CREDS']
    elif 'LAKEDEV' in base_path or 'LAKETEST' in base_path:
        creds = creds['DEV_CREDS']
    else:
        creds = creds['PROD_CREDS']

    return creds


def get_available_backups(qc_config_name, mapped_columns: list, creds: dict):
    backups_query = '''
            SELECT  B.rs_id, B.backup_order,
                    T.rs_flat_name, T.rs_display_name, T.rs_field_name,
                    B.backup_type, B.backup_args,
                    B.backup_description
            FROM (
                SELECT * FROM QC_BACKUPS
                WHERE backup_type NOT IN (%s)
            ) AS B,
            (
                SELECT C.rs_id, C.rs_flat_name, C.rs_field_name,
                       C.rs_display_name, R.qc_config_name
                FROM QC_RULES AS R
                LEFT JOIN WL_CONFIG AS C
                ON R.rs_id = C.rs_id
                WHERE R.impute_flag = 1
                AND R.qc_config_name = '%s'
                AND C.rs_field_name NOT IN (%s)
                ) AS T
            WHERE B.rs_id = T.rs_id
            AND B.qc_config_name = T.qc_config_name
            ''' % (str(INVALID_BACKUPS)[1:-1], qc_config_name, str(mapped_columns)[1:-1])

    rs_name_query = '''
        SELECT rs_flat_name, rs_field_name, rs_display_name
        FROM WL_CONFIG
        WHERE rs_ui_flag = 'TRUE';
    '''

    conn = MySQL.connect(host=creds['host'], user=creds['user'], password=creds['pass'], database=creds['db'], port=creds['port'])
    try:
        cs = conn.cursor()
        cs.execute(backups_query)
        res = cs.fetchall()
        desc = cs.description
        cs.execute(rs_name_query)
        rs_names = cs.fetchall()
        rs_names_cols = cs.description
        cs.close()
    finally:
        conn.close()

    rs_names = pd.DataFrame(rs_names, columns=[c[0].lower() for c in rs_names_cols])

    if len(res) < 1:
        return None, None

    df = pd.DataFrame(res, columns=[c[0].lower() for c in desc])

    return df, rs_names


def label_backups(unmapped_backups_df: pd.DataFrame, mapped_cols: list):
    ub = unmapped_backups_df.to_dict('index')
    ub_filtered = []

    for b_index in ub:

        used_cols = set()
        row = ub[b_index]
        backup_args = row['backup_args']

        backup_args = backup_args.replace('{' + row['rs_flat_name'] + '}.isna()', '')
        used_cols.update([c.replace('{', '').replace('}', '') for c in re.findall(FIELD_PATTERN, backup_args)])

        if row['backup_type'] == 'RowFunction':
            # nothing additional to do
            pass

        elif row['backup_type'] == 'Replace':
            # nothing additional to do
            pass

        elif row['backup_type'] == 'Field':
            used_cols.add(backup_args)

        elif row['backup_type'] == 'DateDifference':
            used_cols.update(backup_args.split(',')[:2])

        elif row['backup_type'] == 'DateAdd':
            used_cols.add(backup_args.split(',')[0])

        elif row['backup_type'] in ['IfElse', 'Switch']:
            if 'Summary(' in backup_args:
                continue
            if 'Field(' in backup_args:
                field_backup = backup_args.split('Field(')[1].split(')')[0].strip()
                used_cols.add(field_backup)

        elif row['backup_type'] == 'PublicDataSummary':
            # if we decide these are valid, update logic here to query QC_PUBLIC_DATA_BACKUPS_CONFIG
            # for the cohort_fields and cohort_bins
            # change `Vintage` to origination date, add cohort_fields to used_cols,
            pass

        if row['rs_flat_name'] in used_cols:
            continue
        if len(used_cols) < 1:
            continue

        row['required_fields'] = list(used_cols)
        ub_filtered.append(row)

    ub_labled = check_required_fields(ub_filtered, mapped_cols)

    return ub_labled


def check_required_fields(backup_list: list, mapped_cols: list):

    imputed_cols = set()
    while True:
        total_cols = mapped_cols + list(imputed_cols)
        backup_list_updated = []
        for backup in backup_list:
            req_fields_updated = {}
            req_field_mapped_count = 0
            req_field_calc_count = 0
            for req_field in backup['required_fields']:
                if req_field in mapped_cols:
                    req_fields_updated[req_field] = 'mapped'
                    req_field_mapped_count += 1
                elif req_field in imputed_cols:
                    req_fields_updated[req_field] = 'derivable'
                    req_field_calc_count += 1
                else:
                    req_fields_updated[req_field] = 'unmapped'

            if req_field_mapped_count + req_field_calc_count == len(backup['required_fields']):
                imputed_cols.add(backup['rs_flat_name'])
                if req_field_calc_count == 0:
                    backup['derivable_status'] = 'green'
                else:
                    backup['derivable_status'] = 'yellow'
            else:
                backup['derivable_status'] = 'red'

            backup['required_fields'] = req_fields_updated
            backup_list_updated.append(backup)

        if len(total_cols) == len(mapped_cols) + len(imputed_cols):
            return backup_list_updated


def get_derivable_unmapped(mapped_fields, base_path: str, qc_config_name='Default_QC_Config', test=False, return_str=True):

    if type(mapped_fields) == str:
        mapped_fields = [s.strip().replace('\'', '') for s in mapped_fields.split(',')]

    field_response_keys = ['derivable_status', 'rs_id', 'rs_field_name', 'rs_flat_name', 'rs_display_name',
                           'backup_type', 'backup_description', 'required_fields']
    response = []
    creds = get_config_creds(base_path, test=test)
    unmapped_backups, rs_field_key = get_available_backups(qc_config_name, mapped_fields, creds)
    if unmapped_backups is None:
        if return_str:
            return json.dumps({'unmapped_qc': []}, indent=4)
        else:
            return []
    mapped_fields = list(rs_field_key.loc[rs_field_key['rs_field_name'].isin(mapped_fields)]['rs_flat_name'].values)
    ub_labled = label_backups(unmapped_backups, mapped_fields)

    temp_ub = []
    for backup in ub_labled:
        req_fields = {}
        for field in backup['required_fields']:
            try:
                display_name = rs_field_key.loc[rs_field_key['rs_flat_name'] == field]['rs_display_name'].iloc[0]

            except:
                print(rs_field_key)
                raise
            req_fields[display_name] = backup['required_fields'][field]
        backup['required_fields'] = req_fields
        temp_ub.append(backup)
    ub_labled = temp_ub

    unmapped_fields = {b['rs_flat_name'] for b in ub_labled}
    for field in unmapped_fields:
        field_response = {}
        derivable = sorted(
            [b for b in ub_labled if b['derivable_status'] == 'green' and b['rs_flat_name'] == field],
            key=lambda b: b['backup_order']
        )
        if len(derivable) < 1:
            derivable = sorted(
                [b for b in ub_labled if b['derivable_status'] == 'yellow' and b['rs_flat_name'] == field],
                key=lambda b: b['backup_order']
            )
        if len(derivable) > 0:
            backup = derivable[0]
            for rkey in field_response_keys:
                field_response[rkey] = backup[rkey]

        else:
            non_derivable = sorted(
                [b for b in ub_labled if b['derivable_status'] == 'red' and b['rs_flat_name'] == field],
                key=lambda b: b['backup_order']
            )
            backup_types = []
            backup_descriptions = []
            req_field_sets = []
            for backup in non_derivable:
                req_field_sets.append(backup['required_fields'])
                backup_types.append(backup['backup_type'])
                backup_descriptions.append(backup['backup_description'])

            field_response['derivable_status'] = 'red'
            field_response['rs_id'] = non_derivable[0]['rs_id']
            field_response['rs_field_name'] = non_derivable[0]['rs_field_name']
            field_response['rs_flat_name'] = non_derivable[0]['rs_flat_name']
            field_response['rs_display_name'] = non_derivable[0]['rs_display_name']
            field_response['backup_type'] = backup_types
            field_response['backup_description'] = backup_descriptions
            field_response['required_fields'] = req_field_sets

        response.append(field_response)

    if return_str:
        response = {'unmapped_qc': response}
        response = json.dumps(response, indent=4)

    return response


if __name__ == '__main__':
    global resultString
    resultString = ""

    try:
        print("incomingQuery: " + incomingQuery)
        print("ETL_BASE_DIR: " + ETL_BASE_DIR)
        mapped_fields_list = json.loads(incomingQuery)['mapped_fields']
        resultString = get_derivable_unmapped(mapped_fields_list, ETL_BASE_DIR)
        print(resultString)
    except Exception as e:
        print(e)




