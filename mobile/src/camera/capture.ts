// Takes a photo or picks one from the gallery, and returns a JPEG with a long edge of 1600 px.

import { ImageManipulator, SaveFormat } from "expo-image-manipulator";
import * as ImagePicker from "expo-image-picker";

import { resizeTarget } from "./resize";

export interface CapturedImage {
  uri: string;
  mime: "image/jpeg";
}

export type CaptureKind = "prescription" | "pack";

const PICKER_OPTIONS: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 1, allowsEditing: false };

export type CaptureSource = "camera" | "gallery";

async function pick(source: CaptureSource): Promise<ImagePicker.ImagePickerAsset | null> {
  let result: ImagePicker.ImagePickerResult | null = null;
  if (source === "camera") try {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (perm.granted) result = await ImagePicker.launchCameraAsync(PICKER_OPTIONS);
  } catch {
    // No camera (emulator): fall through to the gallery.
  }
  result ??= await ImagePicker.launchImageLibraryAsync(PICKER_OPTIONS);
  return result.canceled ? null : (result.assets[0] ?? null);
}

// Returns null when the person cancels.
export async function capture(_kind: CaptureKind, source: CaptureSource = "camera"): Promise<CapturedImage | null> {
  const asset = await pick(source);
  if (!asset) return null;
  const context = ImageManipulator.manipulate(asset.uri);
  const target = resizeTarget(asset.width, asset.height);
  if (target) context.resize(target);
  const image = await context.renderAsync();
  const saved = await image.saveAsync({ format: SaveFormat.JPEG, compress: 0.85 });
  return { uri: saved.uri, mime: "image/jpeg" };
}
