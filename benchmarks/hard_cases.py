"""A third, frozen, hand-labelled set of difficult extraction examples.

Created before the corresponding implementation changes. These are authored
stress examples, not quotations from court cases or the hidden benchmark.

Annotation review: seven cases using only №152-ФЗ were corrected to an
unknown ID: both 330 (2006) and 367 (2003) share that number. The published
before/after reports both use this reviewed annotation, with identical hashes.
"""


def L(law=None, article=None, point=None, subpoint=None):
    return {"law_id": law, "article": article, "point_article": point,
            "subpoint_article": subpoint}


CASES = [
    ("subpoints_then_whole_point", "nested_scopes", "пп. а, б п. 2, п. 3 ст. 10 НК РФ", [L(15,"10","2","а"),L(15,"10","2","б"),L(15,"10","3")]),
    ("three_different_scopes", "nested_scopes", "п. 2 ст. 10, п. 3 ст. 11 и пп. а п. 4 ст. 12 НК РФ", [L(15,"10","2"),L(15,"11","3"),L(15,"12","4","а")]),
    ("parenthesized_point_lists", "nested_scopes", "ст. 10 (п. 2, 3), ст. 11 (п. 4) НК РФ", [L(15,"10","2"),L(15,"10","3"),L(15,"11","4")]),
    ("shared_laws_two_scopes", "nested_scopes", "ст. 10 п. 1, 2; ст. 20 п. 3, 4 НК РФ и ГК РФ", [L(law,art,p) for art,points in [("10",["1","2"]),("20",["3","4"])] for law in [15,5] for p in points]),
    ("two_headings", "nested_scopes", "НК РФ: ст. 10 п. 1, ст. 20 п. 2; ГК РФ: ст. 30 п. 3", [L(15,"10","1"),L(15,"20","2"),L(5,"30","3")]),
    ("nested_mixed_direction", "nested_scopes", "подп. а п. 1 ст. 10; ст. 20 (п. 2 подп. б) НК РФ", [L(15,"10","1","а"),L(15,"20","2","б")]),
    ("three_explicit_laws", "nested_scopes", "п. 1 ст. 10 НК РФ, п. 2 ст. 20 ГК РФ и п. 3 ст. 30 УК РФ", [L(15,"10","1"),L(5,"20","2"),L(13,"30","3")]),
    ("subpoint_scope_boundaries", "nested_scopes", "п. 1 подп. а и б, п. 2 подп. в и г ст. 10 НК РФ", [L(15,"10","1","а"),L(15,"10","1","б"),L(15,"10","2","в"),L(15,"10","2","г")]),
    ("edition_date_only", "document_headers", "ст. 14 ФЗ №152-ФЗ (ред. от 01.01.2020)", [L(None,"14")]),
    ("edition_long_word", "document_headers", "ст. 14 ФЗ №152-ФЗ (в редакции от 01.01.2020)", [L(None,"14")]),
    ("original_date_and_edition", "document_headers", "ст. 10 ФЗ №127-ФЗ от 26.10.2002 (ред. от 01.01.2020)", [L(386,"10")]),
    ("number_and_coordinated_codex", "document_headers", "ст. 14 ФЗ №152-ФЗ и НК РФ", [L(None,"14"),L(15,"14")]),
    ("number_and_coordinated_heading", "document_headers", "ФЗ №152-ФЗ и НК РФ: ст. 14", [L(None,"14"),L(15,"14")]),
    ("document_then_unrelated_codex", "document_headers", "ст. 14 ФЗ №152-ФЗ, а ГК РФ назван отдельно", [L(None,"14"),L(5)]),
    ("metadata_wrapped_number", "document_headers", "ст. 14 ФЗ от 27.07.2006\n№152-ФЗ", [L(330,"14")]),
    ("metadata_wrapped_month", "document_headers", "ст. 10 ФЗ от 26\nоктября 2002 года\n№127-ФЗ", [L(386,"10")]),
    ("unknown_number_edition_date", "document_headers", "ст. 14 ФЗ №999999-ФЗ (ред. от 27.07.2006)", [L(None,"14")]),
    ("two_document_headers", "document_headers", "ст. 14 ФЗ №152-ФЗ и ст. 20 ФЗ №3-ФЗ от 07.02.2011", [L(None,"14"),L(249,"20")]),
    ("two_laws_without_norm", "document_headers", "Согласно ФЗ №152-ФЗ и ФЗ №127-ФЗ от 26.10.2002", [L(None),L(386)]),
    ("unknown_number_does_not_borrow_next_date", "document_headers", "ст. 1 ФЗ №999999-ФЗ и ст. 2 ФЗ №127-ФЗ от 26.10.2002", [L(None,"1"),L(386,"2")]),
    ("same_point", "deep_context", "п. 2 ст. 10 НК РФ. подп. б того же пункта.", [L(15,"10","2"),L(15,"10","2","б")]),
    ("same_part", "deep_context", "ч. 3 ст. 10 УК РФ. подп. а этой части.", [L(13,"10","3"),L(13,"10","3","а")]),
    ("mentioned_article", "deep_context", "п. 2 ст. 10 НК РФ. п. 3 упомянутой статьи.", [L(15,"10","2"),L(15,"10","3")]),
    ("named_article", "deep_context", "ст. 10 ГК РФ. п. 2 названной статьи.", [L(5,"10"),L(5,"10","2")]),
    ("possessive_before_point", "deep_context", "ст. 10 НК РФ. Применяется её пункт 2.", [L(15,"10"),L(15,"10","2")]),
    ("possessive_before_subpoint", "deep_context", "п. 2 ст. 10 НК РФ. Его подпункт б указан отдельно.", [L(15,"10","2"),L(15,"10","2","б")]),
    ("ambiguous_previous_points", "deep_context", "п. 1, 2 ст. 10 НК РФ. подп. а того же пункта.", [L(15,"10","1"),L(15,"10","2"),L(None,None,None,"а")]),
    ("point_context_paragraph_boundary", "deep_context", "п. 2 ст. 10 НК РФ.\n\nподп. б данного пункта.", [L(15,"10","2"),L(None,None,None,"б")]),
    ("unknown_antecedent_point", "deep_context", "п. 2 ст. 10 неизвестного кодекса. подп. б того же пункта.", [L(None,"10","2"),L(None,"10","2","б")]),
    ("zero_id_point_context", "deep_context", "п. 2 ст. 10 АПК РФ. подп. б указанного пункта.", [L(0,"10","2"),L(0,"10","2","б")]),
    ("context_chain", "deep_context", "ст. 10 НК РФ. п. 2 этой статьи. подп. б этого пункта.", [L(15,"10"),L(15,"10","2"),L(15,"10","2","б")]),
    ("unknown_law_blocks_known_point", "deep_context", "п. 2 ст. 10 НК РФ. ст. 20 неизвестного кодекса. подп. б этого пункта.", [L(15,"10","2"),L(None,"20"),L(None,None,None,"б")]),
    ("ocr_markers", "identifiers", "cтaтья 12 HК РФ", [L(15,"12")]),
    ("typo_two_markers", "identifiers", "пукнта 2 сттаьи 10 НК РФ", [L(15,"10","2")]),
    ("typo_subpoint_marker", "identifiers", "подпукнт «б» пукнта 2 статьи 10 НК РФ", [L(15,"10","2","б")]),
    ("caret_article", "identifiers", "ст. 20^1 НК РФ", [L(15,"20.1")]),
    ("superscript_control", "identifiers", "ст. 20¹ НК РФ", [L(15,"20.1")]),
    ("alphanumeric_subpoints", "identifiers", "пп. 1а и 1б п. 2 ст. 10 НК РФ", [L(15,"10","2","1а"),L(15,"10","2","1б")]),
    ("alphanumeric_article", "identifiers", "ст. 12а НК РФ", [L(15,"12а")]),
    ("padded_decimal_range", "identifiers", "п. 1.01–1.03 ст. 10 НК РФ", [L(15,"10",p) for p in ["1.01","1.02","1.03"]]),
    ("word_article_range", "identifiers", "в статьях с 2 по 4 НК РФ", [L(15,a) for a in ["2","3","4"]]),
    ("word_point_range", "identifiers", "в пунктах от 2 до 4 статьи 10 НК РФ", [L(15,"10",p) for p in ["2","3","4"]]),
    ("russian_letter_range", "identifiers", "пп. «а»–«в» и «д» п. 2 ст. 10 НК РФ", [L(15,"10","2",s) for s in ["а","б","в","д"]]),
    ("latin_letter_range", "identifiers", "пп. «a»–«c» п. 2 ст. 10 НК РФ", [L(15,"10","2",s) for s in ["a","b","c"]]),
    ("undelimited_definition", "scoped_aliases", "ст. 14 Закона «О персональных данных» (далее Закон). ст. 15 Закона.", [L(330,"14"),L(330,"15")]),
    ("named_definition", "scoped_aliases", "ст. 14 Закона «О персональных данных» (далее именуемый — Закон). ст. 15 Закона.", [L(330,"14"),L(330,"15")]),
    ("two_custom_definitions", "scoped_aliases", "ст. 14 Закона «О персональных данных» (далее — Закон А). ст. 20 Закона «О полиции» (далее — Закон Б). ст. 15 Закона А и ст. 21 Закона Б.", [L(330,"14"),L(249,"20"),L(330,"15"),L(249,"21")]),
    ("longest_local_alias", "scoped_aliases", "ст. 20 Закона «О полиции» (далее — Закон). ст. 14 Закона «О персональных данных» (далее — Закон о данных). ст. 15 Закона о данных и ст. 21 Закона.", [L(249,"20"),L(330,"14"),L(330,"15"),L(249,"21")]),
    ("local_alias_overrides_global_acronym", "scoped_aliases", "ст. 1 НК РФ. ст. 14 Закона «О персональных данных» (далее — НК). ст. 15 НК.", [L(15,"1"),L(330,"14"),L(330,"15")]),
    ("definition_with_number", "scoped_aliases", "ст. 14 Закона «О персональных данных» (далее — Закон №152). ст. 15 Закона №152.", [L(330,"14"),L(330,"15")]),
    ("local_alias_not_defined_yet", "scoped_aliases", "ст. 15 Закона о данных. ст. 14 Закона «О персональных данных» (далее — Закон о данных).", [L(None,"15"),L(330,"14")]),
    ("unknown_definition_no_old_binding", "scoped_aliases", "ст. 14 Закона «О персональных данных» (далее — Закон). ст. 1 неизвестного документа (далее — Закон). ст. 2 Закона.", [L(330,"14"),L(None,"1"),L(None,"2")]),
    ("journal_article_abbreviation", "precision_guards", "Ст. о налогах опубликована в газете 10 октября.", []),
    ("management_company_after_cue", "precision_guards", "Согласно УК «Дом» подано обращение собственников.", []),
    ("apartment_complex_after_cue", "precision_guards", "Согласно ЖК «Солнечный» квартира находится на пятом этаже.", []),
    ("clock_short_minutes", "precision_guards", "Продолжительность: 2 ч. 30 м.", []),
    ("multiple_clock_values", "precision_guards", "Встречи в 10 ч. 30 мин. и в 12 ч. 15 мин.", []),
    ("frequent_is_not_part", "precision_guards", "Он повторял это часто 10 раз за день.", []),
    ("cyrillic_words_not_labels", "precision_guards", "Статистика, пунктир и частота 10 Гц не являются ссылками.", []),
    ("legal_fields_must_survive_noise", "precision_guards", "В 10 ч. 30 мин. обсудили п. 2 ст. 10 АПК РФ; УК «Дом» обслуживает здание.", [L(0,"10","2")]),
    ("unknown_huge_article_kept", "precision_guards", "ст. 999999999 НК РФ", [L(15,"999999999")]),
    ("unknown_mixed_case_not_guessed", "precision_guards", "ст. 10 Неведомого кодекса и ст. 20 ЫК РФ", [L(None,"10"),L(None,"20")]),
    ("fully_quoted_citation", "precision_guards", "В тексте приведено: «пп. а п. 2 ст. 10 НК РФ».", [L(15,"10","2","а")]),
    ("no_space_markers_control", "precision_guards", "пп.1п.2ст.3НК РФ", [L(15,"3","2","1")]),
]


def cases():
    return [{"id": name, "group": group, "text": text, "expected": expected}
            for name, group, text, expected in CASES]
