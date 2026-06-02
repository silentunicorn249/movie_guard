import mongoose from 'mongoose';

/**
 * STRICT SCHEMA DEFINITION
 * * This utility maps a TypeScript Interface (T) to a Mongoose Schema Definition.
 * It enforces that:
 * 1. Every key in the Interface MUST exist in the Schema.
 * 2. The 'type' in Mongoose matches the primitive type in TypeScript.
 */
export type StrictSchemaDefinition<T> = {
  [K in keyof T]: {
    // 1. Map TS Primitives to Mongoose Constructors
    type: T[K] extends string ? StringConstructor
        : T[K] extends number ? NumberConstructor
        : T[K] extends boolean ? BooleanConstructor
        : T[K] extends Date ? DateConstructor
        : T[K] extends Array<string> ? [StringConstructor] // Handle string arrays
        : T[K] extends Array<number> ? [NumberConstructor] // Handle number arrays
        : any; // Fallback for complex nested objects or ObjectId

    // 2. Standard Mongoose Options
    required?: boolean;
    default?: any;
    unique?: boolean;
    sparse?: boolean;
    index?: boolean;
    select?: boolean;
    match?: RegExp;
    
    // 3. Validation Options
    enum?: readonly string[] | string[];
    min?: number;
    max?: number;
    minLength?: number;
    maxLength?: number;
    trim?: boolean;
    uppercase?: boolean;
    lowercase?: boolean;
    
    // 4. Custom Validator Functions
    validate?: {
      validator: (value: any) => boolean | Promise<boolean>;
      message: string;
    };
  }
};