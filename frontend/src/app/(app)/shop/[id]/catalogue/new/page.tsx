'use client';

import { useParams } from 'next/navigation';
import { NewItem } from '@/features/catalogue/item-pages';

export default function NewItemPage() {
  return <NewItem businessId={useParams<{ id: string }>()?.id ?? ''} />;
}
