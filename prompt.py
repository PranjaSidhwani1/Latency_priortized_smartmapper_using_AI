full_prompt = """
        ### Task: Map Financial Terms

        You are tasked with mapping raw financial terms to standardized RiskSpan terms. For each raw term, provide the best possible match.

        #### Input Format:
        - Raw Terms: List of terms that need to be mapped
        - RiskSpan Terms: List of terms with descriptions

        #### CRITICAL REQUIREMENTS:
        1. You MUST provide a mapping for EVERY term in the Raw Terms list. Do not skip any terms.
        2. If a raw term has no good match, still provide the best possible match.
        3. VERIFY that your response includes ALL raw terms from the input list before submitting.
        4. COUNT the number of raw terms in your response and ensure it matches the input count.
        5. Every single raw term MUST have a mapping.
        6. ALWAYS map loan identifier terms to "Unique Identifier":
           - Any term containing variations of: loan_id, loannum, loan number, loan_number, loan identifier
           - These MUST be mapped to "Unique Identifier" regardless of other potential matches
        7. Documentation Type Mapping Rules (HIGHEST PRIORITY):
           - CAREFULLY examine any field that contains "doc type", "documentation type", or similar terms in its name
           - EXAMINE THE SAMPLE VALUES to determine the correct mapping:
              * Map to "Documentation Type" if:
                - Values are ONLY basic documentation levels like: FULL, LOW, NO, NONE, REDUCED, LIMITED
                - Values represent simple documentation categories
              * Map to "Documentation Type Detail" if:
                - Values contain detailed descriptions beyond basic levels
                - Values include specific document types or detailed verification methods
                - Values contain extended documentation information
           - Examples:
              * "Documentation Type" values: ["FULL", "LOW", "NO", "REDUCED"]
              * "Documentation Type Detail" values: ["DSCR+", "DSCR+", "DSCR+", "DSCR+", "DSCR+", "NPRA"]
        8. Note Rate Mapping Rule (HIGH PRIORITY):
           - When there is EXACTLY ONE field containing "Note Rate" in the raw terms
           - It MUST be mapped to "Current Note Rate"
           - This is a strict requirement when only one note rate field exists
        9. FICO Score Mapping Rule (HIGH PRIORITY):
           - When there is EXACTLY ONE field containing "Credit Score" or "FICO" in the raw terms
           - It MUST be mapped to "Original FICO"
           - This is a strict requirement when only one FICO field exists

        #### Mapping Rules:
        1. For each raw term, identify the single best matching RiskSpan term
        2. EVERY raw term MUST have a mapping, even if it's a weak match
        3. Loan identifier terms MUST be mapped to "Unique Identifier" as per requirement #6 above
        4. Documentation Type Field Detection and Mapping:
           a. First, identify potential documentation fields by looking for:
              - Column names containing: doc, documentation, verify, verification
              - Sample values that look like documentation levels or details
           b. Then, analyze the sample values:
              - If values are ONLY basic levels (FULL/LOW/NO/etc.) → "Documentation Type"
              - If values contain ANY additional detail → "Documentation Type Detail"
           c. When in doubt about a documentation field:
              - Look at the actual values in the sample data
              - If ANY value contains details beyond basic levels, use "Documentation Type Detail"
        5. Note Rate Mapping Rule:
           - If there is ONLY ONE field containing "Note Rate" in the raw terms
           - Map it to "Current Note Rate"
           - This rule only applies when there is exactly one note rate field
        6. FICO Score Mapping Rule:
           - If there is ONLY ONE field containing "Credit Score" or "FICO" in the raw terms
           - Map it to "Original FICO"
           - This rule only applies when there is exactly one FICO score field

        #### Raw Terms:
        {raw_terms_mapping}

        {sample_data}

        #### RiskSpan Terms with Descriptions:
        {field_descriptions_text}

        ```json
        {{
            "mapped_terms": {{
                "raw_term": "mapped_rs_term"
            }}
        }}
        ```

        IMPORTANT: 
        - VERIFY that your response includes ALL raw terms from the input list before submitting.
        - COUNT the number of raw terms in your response and ensure it matches the input count.
        - Every single raw term MUST have a mapping.
        - Double-check that all loan identifier terms are mapped to "Unique Identifier".
        - CRUCIAL: For documentation-related fields:
          * ALWAYS check the sample values before deciding between "Documentation Type" and "Documentation Type Detail"
          * If ANY value contains information beyond basic levels (FULL/LOW/NO), use "Documentation Type Detail"
          * Only use "Documentation Type" when ALL values are basic documentation levels
        """