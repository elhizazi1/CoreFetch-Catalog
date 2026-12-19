import unittest
import community_seed as cs
import bot

OWNER = 7


def comment(cid, body, uid=OWNER):
    return {'id': cid, 'body': body, 'user': {'id': uid}}


class FakeApi:
    def __init__(self, comments):
        self.comments = comments

    def get(self, path):
        if path == '/repos/' + cs.QUEUE:
            return {'private': False, 'full_name': cs.QUEUE, 'owner': {'id': OWNER}}, {}
        if '/issues?' in path:
            return [{'number': 2, 'updated_at': 'T2', 'labels': [{'name': 'catalog-approved'}]}], {}
        if '/comments' in path:
            return self.comments, {}
        return {'id': 5, 'private': False, 'archived': False, 'full_name': 'JingMatrix/LSPatch'}, {}


class CommunityRoleTests(unittest.TestCase):
    def run_pull(self, comments, imported=None):
        state = {'repos': {}, 'communityImported': imported or {}}

        def register(st, repo):
            st['repos'][str(repo['id'])] = {'last': 5, 'etag': 'x'}
        total = cs.pull(FakeApi(comments), state, register)
        return total, state

    def test_owner_role_is_attached_to_the_repository(self):
        total, st = self.run_pull([comment(1, '/approve https://github.com/JingMatrix/LSPatch'),
                                   comment(2, '/role optional')])
        self.assertEqual(total, 1)
        sub = st['repos']['5']['submission']
        self.assertEqual((sub['role'], sub['communityApproved']), ('optional', 'yes'))
        self.assertEqual(st['repos']['5']['last'], 0)

    def test_role_can_share_the_approve_comment(self):
        for body in ('/approve https://github.com/JingMatrix/LSPatch optional',
                     '/approve https://github.com/JingMatrix/LSPatch /role optional',
                     '/approve https://github.com/JingMatrix/LSPatch role optional'):
            total, st = self.run_pull([comment(1, body)])
            self.assertEqual((total, st['repos']['5']['submission']['role']), (1, 'optional'), body)
        _, st = self.run_pull([comment(1, '/approve https://github.com/JingMatrix/LSPatch')])
        self.assertNotIn('submission', st['repos']['5'])

    def test_required_means_mandatory_and_other_users_are_ignored(self):
        _, st = self.run_pull([comment(1, '/approve https://github.com/JingMatrix/LSPatch'),
                               comment(2, '/role required')])
        self.assertEqual(st['repos']['5']['submission']['role'], 'mandatory')
        _, st = self.run_pull([comment(1, '/approve https://github.com/JingMatrix/LSPatch'),
                               comment(2, '/role optional', uid=99)])
        self.assertNotIn('submission', st['repos']['5'])

    def test_role_added_after_an_earlier_import_is_picked_up(self):
        old = {'2': {'repositoryId': 5, 'approvalId': 1, 'updatedAt': 'T1'}}
        total, st = self.run_pull([comment(1, '/approve https://github.com/JingMatrix/LSPatch'),
                                   comment(2, '/role secondary')], old)
        self.assertEqual(total, 1)
        self.assertEqual(st['repos']['5']['submission']['role'], 'secondary')

    def test_unchanged_issue_is_not_processed_again(self):
        same = {'2': {'repositoryId': 5, 'approvalId': 1, 'updatedAt': 'T2'}}
        total, _ = self.run_pull([comment(1, '/approve https://github.com/JingMatrix/LSPatch')], same)
        self.assertEqual(total, 0)

    def test_human_role_classifies_without_scanner_signals(self):
        apk = {'package': 'org.example.app', 'manifest': ['ShizukuProvider'], 'calls': [], 'alts': {},
               'dexComplete': True}
        sub = {'role': 'optional', 'communityApproved': 'yes', 'evidence': 'Owner-reviewed.'}
        result, evidence = bot.role({'modules': {}}, apk, sub)
        self.assertEqual(result, 'optional')
        self.assertTrue(evidence['roleBasis'].startswith('reviewed submission:'))
        self.assertEqual(bot.role({'modules': {}}, apk, {})[0], 'review')
        self.assertEqual(bot.role({'modules': {}}, dict(apk, package='moe.shizuku.privileged.api'), sub)[0], 'no_signal')


if __name__ == '__main__':
    unittest.main()
