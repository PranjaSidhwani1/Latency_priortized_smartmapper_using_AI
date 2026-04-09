import pandas as pd
import json
import subprocess

VALUE_LIMIT = 500


def get_column_values(column: str, data: pd.DataFrame, sample_vals: dict, value_limit=500) -> dict:
    """
    Parse the first `value_limit` unique values from `data` for column `column`.
    Return a dict with the keys being the unique values and the values being an index.
    Also, update the `sample_vals` dict with an entry for `column`

    :param value_limit: maximum number of unique values to record
    :param column: column name to parse unique values from
    :param data: pandas dataframe to parse
    :param sample_vals:
    :return: dict of the unique values with k:v pair of UniqueValue:Index
    :updates: sample_vals - adds entry for the given `column` to the sample_vals dict where the value is the first
    5 unique values joined by carriage returns
    """
    unq = data[column].drop_duplicates()
    str_vals = unq[:value_limit].dropna().str.upper()
    str_vals = str_vals[str_vals.astype(bool)].unique()
    unique_vals = dict(zip(str_vals, range(len(str_vals))))
    sample_vals[column] = '&#13;'.join(str_vals[:5])
    return unique_vals


def get_file_descriptor(fname: str) -> str:
    """
    Get the file descriptor for the given file name.

    Args:
        fname (str): The name of the file to retrieve the file descriptor.

    Returns:
        str: The file descriptor associated with the file.
    """
    ''' identify encoding from reading first 4 chars. '''
    return subprocess.getoutput(f"file -b {fname}")


def identify_file_encoding(file_descriptor: str) -> str:
    """
    Identify the encoding of a file based on the given file descriptor.

    Args:
        file_descriptor (str): The file descriptor of the file.

    Returns:
        str: The encoding of the file.

    Raises:
        FileNotFoundError: If the specified file descriptor does not correspond
            to a valid file.

    Examples:
        >>> encoding = identify_file_encoding('example.txt')
        >>> encoding
        'UTF-8'
    """
    if 'UTF-8' in file_descriptor:
        file_encoder = 'utf-8'
    else:
        file_encoder = 'ISO-8859-1'

    return file_encoder


def load_file(file_path: str, sheetname=0) -> pd.DataFrame:
    """
    Load the data at `file_path` into a dataframe. Can handle latin-1 and UTF-8
    file encodings, otherwise raises an exception.

    :param file_path: path to file to be parsed
    :param sheetname: sheetname if file is excel workbook
    :return: dataframe containing the data located at file_path
    """

    if file_path.endswith('.xlsx'):
        df = pd.read_excel(file_path, sheet_name=sheetname, keep_default_na=False, dtype=str)
    elif file_path.endswith('.csv'):
        try:
            file_descriptor = get_file_descriptor(file_path)
            encoding_cd = identify_file_encoding(file_descriptor)

            df = pd.read_csv(file_path, sep=',', encoding=encoding_cd, engine='c', dtype=str)
            #df = pd.read_csv(file_path, sep=',', encoding=encoding_cd, engine='pyarrow')

        except UnicodeDecodeError:
            raise Exception(
                'File encoding is not recognized and the data map may not contain all values for mapping. '
                'Please review the file for special characters, or contact techsupport@riskspan.com.'
            )
    elif file_path.endswith('.xlsb'):
        df = pd.read_excel(file_path, sheetname, engine='pyxlsb', keep_default_na=False, dtype=str)
    else:
        raise Exception(
            'File encoding is not recognized and the data map may not contain all values for mapping. '
            'Please review the file for special characters, or contact techsupport@riskspan.com.'
        )
    return df


def parse_raw_data(fpath: str) -> str:
    """
    Parses the data located at `fpath` for unique values, generates sample value strings to
    be displayed on the UI and returns the results in a JSON string

    :param fpath: path to the data to be parsed
    :return: JSON string of the unique values and sample value strings for each unique value
    """

    df = load_file(fpath)
    df.rename(columns=lambda x: x.strip(), inplace=True)

    sample_vals = {}
    unique_vals = {col: get_column_values(col, df, sample_vals) for col in df.columns}
    result_dict = {
        'uniquelist': unique_vals,
        'sampledata': sample_vals
    }

    result_string = json.dumps(result_dict)

    return result_string


if __name__ == '__main__':
    global resultString
    resultString = ""

    try:
        resultString = parse_raw_data(incomingQuery)
    except Exception as e:
        print(e)
