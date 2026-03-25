import { redirect } from 'next/navigation';

export default function PropertyRedirectPage({ params }: { params: { id: string } }) {
  redirect(`/listings/${params.id}`);
}
