import { useNavigation, type StaticScreenProps } from "@react-navigation/native";
import { handoffRequestTarget } from "@t3tools/client-runtime/handoff-request";
import {
  isAtomCommandInterrupted,
  squashAtomCommandFailure,
} from "@t3tools/client-runtime/state/runtime";
import type { EnvironmentId, ProjectId, ThreadId } from "@t3tools/contracts";
import * as Haptics from "expo-haptics";
import { msg, T, useGT, useMessages } from "gt-react-native";
import { useState } from "react";
import { Platform, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Button } from "../../components/ui/Button";
import { ListChoiceRow } from "../../components/ui/ListChoiceRow";
import { SettingsSection } from "../settings/components/SettingsSection";
import { useHandoffProject } from "./useHandoffProject";
import { AppBar } from "../../components/ui/AppBar";
import { AppText as Text } from "../../components/ui/AppText";
import { ScreenContent } from "../../components/ui/ScreenContent";
import { SheetHeader } from "../../components/ui/SheetHeader";
import { scopedThreadKey } from "../../lib/scopedEntities";
import { NativeStackScreenOptions } from "../../native/StackHeader";
import { useEnvironmentQuery } from "../../state/query";
import { threadHandoffEnvironment } from "../../state/threadHandoff";
import { useAtomCommand } from "../../state/use-atom-command";
import { useQueuedThreadKeys } from "../../state/use-thread-outbox";

const TITLE = msg("Continue on another machine");

type HandoffTarget = { readonly environmentId: EnvironmentId; readonly threadId: ThreadId };

/**
 * Picking a linked machine is separate from confirming the transfer.
 */
export function ThreadHandoffSheet({ route }: StaticScreenProps<HandoffTarget>) {
  const { environmentId, threadId } = route.params;
  const gt = useGT();
  const m = useMessages();
  const navigation = useNavigation();
  const insets = useSafeAreaInsets();
  const targets = useEnvironmentQuery(
    threadHandoffEnvironment.options({ environmentId, input: { threadId } }),
  );
  const start = useAtomCommand(threadHandoffEnvironment.start, { reportFailure: false });
  const [picked, setPicked] = useState<EnvironmentId>();
  const [starting, setStarting] = useState<EnvironmentId | null>(null);
  const [error, setError] = useState<string | null>(null);
  // A message in the outbox exists only on this device, and a moved thread refuses it.
  const outboxWaiting = useQueuedThreadKeys().has(scopedThreadKey(environmentId, threadId));
  const close = () => navigation.goBack();

  const choose = async (target: EnvironmentId, projectId?: ProjectId) => {
    void Haptics.selectionAsync();
    setStarting(target);
    setError(null);
    const result = await start({
      environmentId,
      input: { threadId, environmentId: target, ...(projectId === undefined ? {} : { projectId }) },
    });
    setStarting(null);
    if (result._tag === "Success") {
      // Dismissed meanwhile, a plain goBack would pop the screen underneath instead.
      if (navigation.isFocused()) close();
      return;
    }
    if (isAtomCommandInterrupted(result)) return;
    const failure = squashAtomCommandFailure(result);
    setError(failure instanceof Error ? failure.message : gt`Could not move the thread.`);
  };

  const options = targets.data?.options ?? [];
  const chosen = handoffRequestTarget(options, picked);
  const busy = starting !== null || outboxWaiting || targets.isPending || !targets.isSuccess;
  const needsProject = chosen?.projectSelectionRequired === true;
  const project = useHandoffProject(
    { environmentId, threadId },
    chosen?.environmentId,
    needsProject,
    busy,
    chosen?.projectChoices,
  );
  const content = (
    <ScrollView
      className="flex-1"
      contentInsetAdjustmentBehavior={Platform.OS === "ios" ? "automatic" : "never"}
      contentContainerClassName="px-5 pt-4"
      contentContainerStyle={{ paddingBottom: Math.max(insets.bottom, 16) + 8 }}
    >
      <Text className="pb-2 text-sm leading-normal text-foreground-secondary">
        <T>
          The thread moves with its conversation and its code, including commits you have not pushed
          and uncommitted changes. This copy becomes read-only.
        </T>
      </Text>
      {outboxWaiting ? (
        <Text accessibilityRole="alert" className="pt-2 text-sm text-danger-foreground">
          <T>A message is still waiting to send from this device. Send or discard it first.</T>
        </Text>
      ) : null}
      {targets.data === null ? (
        <Text className="pt-4 text-sm text-foreground-muted">
          {targets.error ?? gt`Asking linked machines…`}
        </Text>
      ) : options.length === 0 ? (
        <Text className="pt-4 text-sm text-foreground-muted">
          <T>This machine has no linked machines. Link one in Settings on desktop or web.</T>
        </Text>
      ) : (
        <SettingsSection title={gt`Machine`}>
          {options.map((option, index) => (
            <ListChoiceRow
              key={option.environmentId}
              label={
                starting === option.environmentId
                  ? gt`Moving to ${{ machine: option.label }}…`
                  : option.label
              }
              {...(option.reason === null ? {} : { description: option.reason })}
              selected={chosen?.environmentId === option.environmentId}
              separated={index > 0}
              disabled={busy || (option.reason !== null && !option.projectSelectionRequired)}
              onPress={() => {
                setError(null);
                setPicked(option.environmentId);
              }}
            />
          ))}
        </SettingsSection>
      )}
      {project.picker}
      {chosen !== undefined && (!needsProject || project.clone || project.projectId) ? (
        <Button
          label={project.clone ? gt`Add project and move` : gt`Move`}
          tone="primary"
          disabled={busy}
          onPress={() => {
            if (project.clone) project.clone();
            else void choose(chosen.environmentId, project.projectId);
          }}
        />
      ) : null}
      {targets.data !== null && targets.error !== null ? (
        <Text accessibilityRole="alert" className="pt-3 text-sm text-danger-foreground">
          {targets.error}
        </Text>
      ) : null}
      <Button
        label={gt`Refresh`}
        tone="text"
        size="compact"
        disabled={starting !== null || targets.isPending}
        loading={targets.isPending}
        onPress={() => {
          setError(null);
          targets.refresh();
        }}
      />
      {error === null ? null : (
        <Text accessibilityRole="alert" className="pt-3 text-sm text-danger-foreground">
          {error}
        </Text>
      )}
    </ScrollView>
  );

  if (Platform.OS === "ios") {
    return (
      <View collapsable={false} className="flex-1 bg-sheet">
        <SheetHeader presentation="native" title={m(TITLE)} onClose={close} />
        {content}
      </View>
    );
  }

  return (
    <View collapsable={false} className="flex-1 bg-header">
      <NativeStackScreenOptions options={{ sheetCornerRadius: 28 }} />
      <AppBar sheet title={m(TITLE)} hideBottomBorder onBack={close} />
      <ScreenContent>{content}</ScreenContent>
    </View>
  );
}
