import { Linking } from 'react-native';
import { telUrl, whatsappUrl } from './search';

async function open(url: string | null): Promise<boolean> {
  if (!url) return false;
  try {
    await Linking.openURL(url);
    return true;
  } catch {
    return false;
  }
}

export const callShop = (phone: string | null | undefined) => open(telUrl(phone));
export const whatsappShop = (phone: string | null | undefined, text?: string) => open(whatsappUrl(phone, text));
