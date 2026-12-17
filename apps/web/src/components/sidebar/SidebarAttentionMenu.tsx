import { scopedThreadKey, scopeThreadRef } from "@t3tools/client-runtime/environment";
import type { EnvironmentThreadShell } from "@t3tools/client-runtime/state/models";
import { resolveThreadRequest } from "@t3tools/client-runtime/state/thread-status";
import type { EnvironmentId, ScopedThreadRef } from "@t3tools/contracts";
import { useGT } from "gt-react";
import { ChevronDownIcon, InboxIcon } from "lucide-react";

import { useOrderWhileOpen } from "../../hooks/useOrderWhileOpen";
import { textDirection } from "../../textDirection";
import { Badge } from "../ui/badge";
import { Menu, MenuItem, MenuPopup, MenuTrigger } from "../ui/menu";
import { SidebarMenuButton } from "../ui/sidebar";
import { resolveThreadStatusPresentation, ThreadTopStatusLabel } from "./SidebarThreadRow";

interface AttentionItem {
  readonly thread: EnvironmentThreadShell;
  readonly status: NonNullable<ReturnType<typeof resolveThreadRequest>>;
  readonly ref: ScopedThreadRef;
  readonly key: string;
}

interface AttentionMenuProps {
  readonly shelves: ReadonlyArray<readonly EnvironmentThreadShell[]>;
  readonly connectedEnvironmentIds: readonly EnvironmentId[];
  readonly projectDisplayNameByKey: ReadonlyMap<string, string>;
  readonly environmentLabelById: ReadonlyMap<EnvironmentId, string>;
  readonly routeRowThreadKey: string | null;
  readonly onSelect: (ref: ScopedThreadRef) => void;
}

export function SidebarAttentionMenu(props: AttentionMenuProps) {
  const gt = useGT();
  const items: AttentionItem[] = [];
  for (const shelf of props.shelves) {
    for (const thread of shelf) {
      const status = resolveThreadRequest(thread);
      if (!status || !props.connectedEnvironmentIds.includes(thread.environmentId)) continue;
      const ref = scopeThreadRef(thread.environmentId, thread.id);
      items.push({ thread, status, ref, key: scopedThreadKey(ref) });
    }
  }
  if (items.length === 0) return null;

  return (
    <div className="mt-1">
      <Menu>
        <MenuTrigger render={<SidebarMenuButton type="button" variant="outline" />}>
          <span className="shrink-0 text-warning-foreground">
            <InboxIcon className="size-4" aria-hidden />
          </span>
          <span className="min-w-0 flex-1 truncate text-sm font-medium">{gt`Needs attention`}</span>
          <Badge variant="warning">{items.length}</Badge>
          <ChevronDownIcon aria-hidden />
        </MenuTrigger>
        <MenuPopup align="start" className="w-80">
          <AttentionRows
            items={items}
            projectDisplayNameByKey={props.projectDisplayNameByKey}
            environmentLabelById={props.environmentLabelById}
            routeRowThreadKey={props.routeRowThreadKey}
            onSelect={props.onSelect}
          />
        </MenuPopup>
      </Menu>
    </div>
  );
}

function itemKey(item: AttentionItem) {
  return item.key;
}

function AttentionRows({
  items,
  projectDisplayNameByKey,
  environmentLabelById,
  routeRowThreadKey,
  onSelect,
}: Omit<AttentionMenuProps, "shelves" | "connectedEnvironmentIds"> & {
  readonly items: readonly AttentionItem[];
}) {
  const gt = useGT();
  const ordered = useOrderWhileOpen(items, itemKey, true);
  return ordered.map(({ thread, status, ref, key }) => {
    const presentation = resolveThreadStatusPresentation(gt, {
      status,
      goal: false,
      woke: false,
      unread: false,
    });
    const project = projectDisplayNameByKey.get(`${thread.environmentId}:${thread.projectId}`);
    const machine =
      environmentLabelById.size > 1 ? environmentLabelById.get(thread.environmentId) : null;
    return (
      <MenuItem
        key={key}
        aria-current={key === routeRowThreadKey ? "page" : undefined}
        onClick={() => onSelect(ref)}
      >
        <span className="flex min-w-0 flex-1 flex-col gap-0.5 py-1">
          <span className="truncate font-medium" dir={textDirection(thread.title)}>
            {thread.title}
          </span>
          <span className="flex items-center gap-2 text-xs">
            {presentation ? (
              <ThreadTopStatusLabel topStatus={presentation} status={status} thread={thread} />
            ) : null}
            <span className="min-w-0 truncate text-muted-foreground">
              {project ? <bdi>{project}</bdi> : null}
              {project && machine ? " · " : null}
              {machine ? <bdi>{machine}</bdi> : null}
            </span>
          </span>
        </span>
      </MenuItem>
    );
  });
}
