def terms(text):
    return {item.strip().lower() for item in (text or "").split(",") if item.strip()}


def jaccard_similarity(first_text, second_text):
    first_set  = terms(first_text)
    second_set = terms(second_text)
    intersection = first_set & second_set
    union        = first_set | second_set
    score = len(intersection) / len(second_set) if second_set else 0
    return score, first_set, second_set, intersection, union
