import unittest

from backend.evidence_guard import evidence_texts, grounding_errors, validate_grounding


class EvidenceGuardTests(unittest.TestCase):
    def test_claim_must_use_number_with_matching_unit_and_object(self):
        payloads = [{
            'evidence_id': 'loan-rule',
            'body': '纸质图书外借周期为 30 天，最多可借 10 本。',
        }]
        errors = grounding_errors([{
            'text': '纸质图书外借周期为 10 天。',
            'evidence_ids': ['loan-rule'],
        }], '纸质图书外借周期为 10 天。', payloads)

        self.assertIn('数字和单位', errors[0])

    def test_supported_claim_and_reply_pass(self):
        payloads = [{
            'evidence_id': 'loan-rule',
            'body': '纸质图书外借周期为 30 天，最多可借 10 本。',
        }]
        errors = grounding_errors([{
            'text': '纸质图书外借周期为 30 天。',
            'evidence_ids': ['loan-rule'],
        }], '纸质图书通常可以借 30 天。', payloads)

        self.assertEqual(errors, [])

    def test_unrelated_claim_cannot_rely_on_generic_overlap(self):
        payloads = [{
            'evidence_id': 'library-hours',
            'body': '图书馆开放时间为 08:00 到 22:00。',
        }]
        errors = grounding_errors([{
            'text': '图书馆补办校园卡需要学生证和现金。',
            'evidence_ids': ['library-hours'],
        }], '图书馆补办校园卡需要学生证和现金。', payloads)

        self.assertTrue(errors)
        self.assertIn('语义支持', errors[0])

    def test_reply_cannot_use_number_omitted_from_claims(self):
        payloads = [{
            'evidence_id': 'loan-rule',
            'body': '纸质图书外借周期为 30 天，最多可借 10 本。',
        }]
        errors = grounding_errors([{
            'text': '纸质图书外借周期为 30 天。',
            'evidence_ids': ['loan-rule'],
        }], '外借周期是 30 天，最多可以借 10 本。', payloads)

        self.assertTrue(any('未进入证据结论' in error for error in errors))

    def test_nested_evidence_does_not_absorb_child_evidence_text(self):
        payloads = [{
            'type': 'course_reviews',
            'course': {
                'evidence_id': 'course-1',
                'name': '合成课程',
                'reviews': [{
                    'evidence_id': 'review-1',
                    'content': '作业需要投入很多时间。',
                }],
            },
        }]
        evidence = evidence_texts(payloads)

        self.assertIn('合成课程', evidence['course-1'])
        self.assertNotIn('作业需要', evidence['course-1'])
        self.assertIn('作业需要', evidence['review-1'])

    def test_semantic_mode_rejects_wrong_unit_that_numeric_mode_accepts(self):
        payloads = [{
            'evidence_id': 'loan-rule',
            'body': '纸质图书外借周期为 30 天，最多可借 10 本。',
        }]
        claims = [{
            'text': '纸质图书外借周期为 10 天。',
            'evidence_ids': ['loan-rule'],
        }]

        self.assertEqual(
            validate_grounding('id_numeric', claims, '外借周期为 10 天。', payloads),
            [],
        )
        self.assertTrue(validate_grounding(
            'semantic', claims, '外借周期为 10 天。', payloads))

    def test_equivalent_decimal_formatting_is_not_rejected(self):
        payloads = [{
            'evidence_id': 'rating',
            'body': '课程平均评分为 4.9。',
        }]
        claims = [{
            'text': '课程平均评分为 4.90。',
            'evidence_ids': ['rating'],
        }]

        self.assertEqual(
            validate_grounding('semantic', claims, '平均评分是 4.90。', payloads),
            [],
        )

    def test_scope_and_negated_requirement_conflicts_are_rejected(self):
        cases = [
            (
                {'evidence_id': 'scope', 'body': '本规则适用于2026学年闵行校区本科新生。'},
                '本规则适用于全体研究生。',
                '适用范围',
            ),
            (
                {'evidence_id': 'card', 'body': '校园卡遗失后应先挂失，再申请补办。'},
                '校园卡遗失后不需要挂失，可以直接补办。',
                '否定',
            ),
        ]
        for payload, claim_text, error_text in cases:
            with self.subTest(claim=claim_text):
                errors = grounding_errors(
                    [{'text': claim_text, 'evidence_ids': [payload['evidence_id']]}],
                    claim_text,
                    [payload],
                )
                self.assertTrue(any(error_text in error for error in errors))


if __name__ == '__main__':
    unittest.main()
