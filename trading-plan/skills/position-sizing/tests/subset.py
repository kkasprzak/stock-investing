"""Comparison for the pinned outputs: every recorded field must come back unchanged. Fields added
later are allowed; a recorded field that changes or disappears is not."""


def assert_kept(case, expected, actual, path="out"):
    if isinstance(expected, dict):
        case.assertIsInstance(actual, dict, path)
        for k, v in expected.items():
            case.assertIn(k, actual, path)
            assert_kept(case, v, actual[k], f"{path}.{k}")
    elif isinstance(expected, list):
        case.assertIsInstance(actual, list, path)
        case.assertEqual(len(expected), len(actual), path)
        for i, (e, a) in enumerate(zip(expected, actual)):
            assert_kept(case, e, a, f"{path}[{i}]")
    else:
        case.assertEqual(expected, actual, path)
