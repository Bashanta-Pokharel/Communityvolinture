from helpers import commit, get_education_lists, run


def terms(text):
    return {item.strip().lower() for item in (text or "").split(",") if item.strip()}


def compare_terms(first_text, second_text):
    first_set = terms(first_text)
    second_set = terms(second_text)
    common = first_set & second_set
    union = first_set | second_set
    score = len(common) / len(second_set) if second_set else 0
    return score, first_set, second_set, common, union


def check_education_qualified(vol_edu, task_min_edu):
    if not task_min_edu or task_min_edu == "No Formal Education Required":
        return True
    _, _, v_ranks, t_ranks = get_education_lists()
    return v_ranks.get(vol_edu, 1) >= t_ranks.get(task_min_edu, 1)


def match_details(profile, task):
    score, vol_skills, req_skills, common_skills, _ = compare_terms(
        profile["skills"], task["required_skills"]
    )
    _, _, _, common_days, _ = compare_terms(profile["availability"], task["availability"])

    all_skills_match = bool(req_skills) and req_skills.issubset(vol_skills)
    edu_qualified = check_education_qualified(
        profile.get("education_level") or "Uneducated / Basic Literacy",
        task.get("min_education") or "No Formal Education Required",
    )
    qualified = (all_skills_match or score > 0.30) and bool(common_days) and edu_qualified

    return {
        "score": score,
        "common_skills": sorted(common_skills),
        "common_days": sorted(common_days),
        "all_skills_match": all_skills_match,
        "edu_qualified": edu_qualified,
        "qualified": qualified,
    }


def refresh_applications(volunteer_id):
    profile = run("SELECT * FROM volunteer_profiles WHERE user_id=?", (volunteer_id,)).fetchone()
    if not profile:
        return
    records = run(
        "SELECT applications.id AS application_id, applications.status AS application_status, tasks.* "
        "FROM applications JOIN tasks ON tasks.id=applications.task_id "
        "WHERE applications.volunteer_id=?",
        (volunteer_id,),
    ).fetchall()
    for record in records:
        result = match_details(profile, record)
        if record["application_status"] not in ("Accepted", "Rejected", "Completed"):
            status = "Pending" if result["qualified"] else "Not qualified"
            run(
                "UPDATE applications SET score=?, status=? WHERE id=?",
                (result["score"], status, record["application_id"]),
            )
    commit()
