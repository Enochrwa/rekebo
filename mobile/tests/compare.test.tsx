import { fireEvent, render, screen } from '@testing-library/react-native';
import { Compare } from '@/features/community/Compare';
import { I18nProvider } from '@/lib/i18n';

test('the before and after seam can be moved by a screen reader', async () => {
  await render(
    <I18nProvider>
      <Compare before={{ url: 'https://media.test/b.jpg' }} after={{ url: 'https://media.test/a.jpg' }} />
    </I18nProvider>,
  );
  const seam = await screen.findByTestId('compare');
  expect(seam.props.accessibilityValue.now).toBe(50);
  await fireEvent(seam, 'accessibilityAction', { nativeEvent: { actionName: 'increment' } });
  expect(screen.getByTestId('compare').props.accessibilityValue.now).toBe(60);
});
