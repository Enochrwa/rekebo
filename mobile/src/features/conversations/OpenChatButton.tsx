import { useMutation } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { View } from 'react-native';
import { push } from '@/lib/nav';
import { Button, ErrorBanner } from '@/ui';
import { useConversationApi } from './api';
import { threadPath, type Side } from './model';

/** Opens (or returns to) the thread for this request and goes there. */
export function OpenChatButton({ side, requestId, businessId, title, testID }: { side: Side; requestId: string; businessId?: string; title: string; testID?: string }) {
  const router = useRouter();
  const api = useConversationApi(side);
  const open = useMutation({
    mutationFn: () => api.open(requestId, businessId),
    onSuccess: (c) => push(router, threadPath(side, c.id)),
  });
  return (
    <View style={{ gap: 8 }}>
      <Button title={title} variant="secondary" loading={open.isPending} onPress={() => open.mutate()} {...(testID ? { testID } : {})} />
      {open.isError ? <ErrorBanner error={open.error} /> : null}
    </View>
  );
}
