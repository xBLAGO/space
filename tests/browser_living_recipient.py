"""Explicit Chromium regression using the local synthetic consent HTTP fixture."""
import os

from test_living_consent_lab import ConsentHTTPTests
from tools.living_consent_lab import PASSWORD, ROLES


class RecipientBrowserTests(ConsentHTTPTests):
    def test_recipient_switch_discards_old_screen_and_delayed_responses(self):
        from playwright.sync_api import expect, sync_playwright

        preview = self.preview()
        status, _, _ = self.act('B', 'send', {
            'nonce': preview['nonce'], 'recipient': 'C', 'text': preview['task']})
        self.assertEqual(status, 200)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ['BLAGO_TEST_CHROME'],
                env={k: v for k, v in os.environ.items() if k not in ('LD_PRELOAD', 'LD_LIBRARY_PATH')})
            page = browser.new_page()
            page.goto(self.origin)
            page.locator('#username').fill(ROLES['C'])
            page.locator('#password').fill(PASSWORD)
            page.locator('#login').click()
            page.locator('#enter').click()
            scenario = page.locator('#scenario')
            card = page.locator('#inbox button')
            task = page.locator('#task')
            offer = page.locator('#offer-area')

            def assert_cleared():
                for field in ('task', 'referrer', 'receipt'):
                    expect(page.locator('#' + field)).to_have_text('')
                expect(page.locator('#opened')).to_be_hidden()
                self.assertTrue(offer.evaluate('(element) => element.hidden'))

            # Hold a real response after the server has processed the request.
            # Returning to the same scenario must still discard the old open.
            held = []
            def hold(route):
                held.append(route)
            page.route('**/api/action', hold)
            with page.expect_request('**/api/action'):
                card.click()
            page.wait_for_function("document.querySelector('#opened').hidden")
            self.assertEqual(len(held), 1)
            route = held[0]
            response = route.fetch()
            scenario.select_option('revoke')
            scenario.select_option('positive')
            expect(card).to_be_visible()
            self.assertEqual(response.status, 200)
            with page.expect_event('requestfinished', predicate=lambda r: r.url.endswith('/api/action')):
                route.fulfill(response=response)
            page.evaluate('() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))')
            assert_cleared()
            page.unroute('**/api/action', hold)
            card.click()
            expect(task).to_have_text(preview['task'])
            expect(offer).to_be_hidden()
            page.locator('#contact').click()
            expect(offer).to_be_visible()
            scenario.select_option('revoke')
            assert_cleared()
            browser.close()

    def test_volunteer_completes_bicycle_help(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ['BLAGO_TEST_CHROME'],
                env={k: v for k, v in os.environ.items() if k not in ('LD_PRELOAD', 'LD_LIBRARY_PATH')})
            pages = {}
            for role, username in ROLES.items():
                page = browser.new_page()
                pages[role] = page
                page.goto(self.origin)
                page.locator('#username').fill(username)
                page.locator('#password').fill(PASSWORD)
                page.locator('#login').click()
                page.locator('#enter').click()
                expect(page.locator('h1')).to_contain_text(role)

            author, intermediary, volunteer = (pages[k] for k in 'ABC')
            author.locator('#allow').click()
            expect(author.locator('#revoke')).to_be_enabled()
            intermediary.locator('#refresh').click()
            intermediary.locator('#match').click()
            expect(intermediary.locator('#message')).to_have_text('Подтверждено локально')
            intermediary.locator('#search').click()
            intermediary.locator('#preview').click()
            intermediary.locator('#send').click()
            expect(intermediary.locator('#message')).to_contain_text('очередь')
            volunteer.locator('#refresh').click()
            volunteer.locator('#inbox button').click()
            volunteer.locator('#contact').click()
            expect(volunteer.locator('#introduction')).to_be_visible()
            author.locator('#refresh').click()
            expect(author.locator('#admission')).to_be_hidden()
            volunteer.locator('#introduce').click()
            expect(volunteer.locator('#message')).to_contain_text('пять минут')
            author.locator('#refresh').click()
            author.locator('#admit').click()
            author.locator('#publish').click()
            expect(author.locator('#status')).to_have_text('Ожидаем предложения')
            volunteer.reload()
            volunteer.locator('#offer-note').fill('Отрегулирую тормоза велосипеда')
            volunteer.locator('#help-offer').click()
            expect(volunteer.locator('#help-status')).to_have_text('Поступило предложение')
            author.locator('#refresh').click()
            author.get_by_role('button', name='Принять предложение').click()
            expect(author.locator('#status')).to_have_text('Помощь согласована')
            volunteer.locator('#refresh').click()
            volunteer.locator('#helper-confirm').click()
            expect(volunteer.locator('#help-status')).to_have_text('Ожидаем второго подтверждения')
            author.locator('#refresh').click()
            expect(author.locator('#status')).to_have_text('Ожидаем второго подтверждения')
            author.locator('#confirm').click()
            done = 'Оба участника подтвердили выполнение'
            expect(author.locator('#status')).to_have_text(done)
            volunteer.reload()
            expect(volunteer.locator('#help-status')).to_have_text(done)
            browser.close()
