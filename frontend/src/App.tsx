import KnowledgeChat from "./pages/KnowledgeChat";
import InboxReview from "./pages/InboxReview";
import ScopeBuilder from "./pages/ScopeBuilder";

const pages = {
  knowledge: KnowledgeChat,
  inbox: InboxReview,
  scope: ScopeBuilder,
} as const;

export type PageId = keyof typeof pages;

export default function App({ page = "knowledge" }: { page?: PageId }) {
  const Page = pages[page];
  return (
    <main>
      <nav>
        <a href="#knowledge">Knowledge</a>
        <a href="#inbox">Inbox</a>
        <a href="#scope">Scope</a>
      </nav>
      <Page />
    </main>
  );
}
