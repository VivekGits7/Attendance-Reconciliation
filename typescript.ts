// %%

console.log("TypeScript learning noteboo`k ∫started 🚀");

// %% 01. PRINTING VALUES

// console.log prints normal information.
console.log("Hello, TypeScript!");
console.log("A number:", 42);

// console.warn prints a warning, while console.error prints an error message.
console.warn("This is a warning example.");
console.error("This is an error example.");

// console.table is useful for arrays of objects.
console.table([
  { name: "Vivek", role: "Developer" },
  { name: "Aarav", role: "Designer" },
]);

// %% 02. VARIABLES: const AND let

// Use const when the variable will not be assigned a new value.
const appName = "Attendance App";

// Use let when the value needs to change later.
let loginCount = 1;
loginCount += 1;

console.log(appName, loginCount);

// Avoid var in modern TypeScript because it has function scope and can be confusing.
// const appName = "Other App"; // Error: a const variable cannot be redeclared here.

// %% 03. PRIMITIVE TYPES AND TYPE INFERENCE

// TypeScript can infer a type from the assigned value.
const inferredLanguage = "TypeScript"; // TypeScript infers string.

// A type annotation explicitly states which values are allowed.
const courseName: string = "TypeScript from Basic to Advanced";
const totalLessons: number = 35;
const isPublished: boolean = true;
const emptyValue: null = null;
const missingValue: undefined = undefined;
const largeNumber: bigint = 9_007_199_254_740_991n;
const uniqueKey: symbol = Symbol("course-key");

console.log({
  inferredLanguage,
  courseName,
  totalLessons,
  isPublished,
  emptyValue,
  missingValue,
  largeNumber,
  uniqueKey,
});

// const invalidNumber: number = "42"; // Error: string is not assignable to number.

// %% 04. any, unknown, void, AND never

// any disables type checking. Use it only when there is no safer option.
let unsafeValue: any = "hello";
unsafeValue = 100;
console.log("any value:", unsafeValue);

// unknown accepts any value but requires a check before it can be used safely.
const unknownValue: unknown = "Learn safely";
if (typeof unknownValue === "string") {
  console.log(unknownValue.toUpperCase());
}

// void means a function does not return a useful value.
function printMessage(message: string): void {
  console.log(message);
}
printMessage("A void function only performs an action.");

// never means a function cannot finish normally.
function createFatalError(message: string): never {
  throw new Error(message);
}
// createFatalError("Stopped forever"); // Uncomment to see a never-returning function.

// %% 05. ARRAYS

// Both syntaxes describe an array containing only strings.
const frameworks: string[] = ["Vue", "React", "Angular"];
const scores: Array<number> = [82, 91, 76];

frameworks.push("Svelte");
console.log("First framework:", frameworks[0]);
console.log("All scores:", scores);

// readonly prevents array mutation through this variable.
const weekdays: readonly string[] = ["Mon", "Tue", "Wed", "Thu", "Fri"];
// weekdays.push("Sat"); // Error: push does not exist on a readonly array.
console.log(weekdays);

// %% 06. TUPLES

// A tuple is an array with a fixed order and known type at each position.
const employeeRecord: [number, string, boolean] = [101, "Vivek", true];
const [employeeId, employeeName, isActive] = employeeRecord;

console.log({ employeeId, employeeName, isActive });

// A readonly tuple cannot be changed after creation.
const coordinates: readonly [number, number] = [19.076, 72.8777];
console.log("Mumbai coordinates:", coordinates);

// %% 07. OBJECT TYPES

// An inline object type describes the required shape of an object.
const basicUser: {
  readonly id: number;
  name: string;
  email?: string;
} = {
  id: 1,
  name: "Vivek",
};

basicUser.name = "Vivek Vishwakarma";
basicUser.email = "vivek@example.com";
// basicUser.id = 2; // Error: id is readonly.

console.log(basicUser);

// %% 08. TYPE ALIASES, UNIONS, AND INTERSECTIONS

// A type alias gives a reusable name to any type.
type Identifier = string | number;

type Profile = {
  id: Identifier;
  name: string;
};

type ContactDetails = {
  email: string;
  phone?: string;
};

// An intersection combines multiple types into one required shape.
type ContactProfile = Profile & ContactDetails;

const contactProfile: ContactProfile = {
  id: "user-101",
  name: "Vivek",
  email: "vivek@example.com",
};

console.log(contactProfile);

// %% 09. INTERFACES AND EXTENDING INTERFACES

// Interfaces describe object contracts and are easy to extend.
interface Person {
  id: number;
  name: string;
  greet(): string;
}

interface Developer extends Person {
  skills: string[];
}

const developer: Developer = {
  id: 7,
  name: "Vivek",
  skills: ["TypeScript", "Vue", "FastAPI"],
  greet() {
    return `Hi, I am ${this.name}.`;
  },
};

console.log(developer.greet(), developer.skills);

// %% 10. ENUMS AND LITERAL TYPES

// A string enum provides a named set of related values.
enum AccountStatus {
  Active = "active",
  Inactive = "inactive",
  Suspended = "suspended",
}

// Literal unions are a lightweight alternative when only exact values are valid.
type Theme = "light" | "dark" | "system";

const currentStatus: AccountStatus = AccountStatus.Active;
const selectedTheme: Theme = "dark";

console.log({ currentStatus, selectedTheme });
// const badTheme: Theme = "blue"; // Error: blue is not an allowed theme.

// %% 11. OPERATORS

const firstNumber = 10;
const secondNumber = 3;

console.log("Addition:", firstNumber + secondNumber);
console.log("Subtraction:", firstNumber - secondNumber);
console.log("Multiplication:", firstNumber * secondNumber);
console.log("Division:", firstNumber / secondNumber);
console.log("Remainder:", firstNumber % secondNumber);
console.log("Power:", firstNumber ** secondNumber);

// Use === and !== so both value and type must match.
console.log("Strict equality:", firstNumber === 10);
console.log("Logical AND:", firstNumber > 5 && secondNumber < 5);
console.log("Logical OR:", firstNumber < 5 || secondNumber < 5);
console.log("Logical NOT:", !false);

// %% 12. CONDITIONS: if, else if, AND else

const attendancePercentage = 82;

if (attendancePercentage >= 90) {
  console.log("Excellent attendance");
} else if (attendancePercentage >= 75) {
  console.log("Attendance is acceptable");
} else {
  console.log("Attendance needs improvement");
}

// A ternary expression chooses one of two values.
const attendanceLabel = attendancePercentage >= 75 ? "Pass" : "Fail";
console.log(attendanceLabel);

// %% 13. switch STATEMENTS AND EXHAUSTIVE CHECKING

type RequestState = "idle" | "loading" | "success" | "error";

function describeRequestState(state: RequestState): string {
  switch (state) {
    case "idle":
      return "Waiting to start";
    case "loading":
      return "Request in progress";
    case "success":
      return "Request completed";
    case "error":
      return "Request failed";
    default: {
      // This catches a missing case if RequestState gains a new value later.
      const unreachable: never = state;
      return unreachable;
    }
  }
}

console.log(describeRequestState("success"));

// %% 14. LOOPS

// for gives complete control over initialization, condition, and increment.
for (let index = 0; index < 3; index += 1) {
  console.log("for index:", index);
}

// for...of reads values from an iterable such as an array.
for (const framework of ["Vue", "React", "Svelte"]) {
  console.log("Framework:", framework);
}

// for...in reads keys from an object.
const loopUser = { name: "Vivek", role: "Developer" };
for (const key in loopUser) {
  console.log(`${key}: ${loopUser[key as keyof typeof loopUser]}`);
}

// while repeats while its condition remains true.
let countdown = 3;
while (countdown > 0) {
  console.log("Countdown:", countdown);
  countdown -= 1;
}

// %% 15. ARRAY METHODS: map, filter, find, AND reduce

const lessonScores = [55, 72, 88, 94];

// map transforms every item and returns a new array.
const doubledScores = lessonScores.map((score) => score * 2);

// filter keeps items that satisfy the condition.
const passingScores = lessonScores.filter((score) => score >= 70);

// find returns the first matching item or undefined.
const firstExcellentScore = lessonScores.find((score) => score >= 90);

// reduce combines all items into one result.
const totalScore = lessonScores.reduce((sum, score) => sum + score, 0);

console.log({ doubledScores, passingScores, firstExcellentScore, totalScore });

// %% 16. BASIC FUNCTIONS

// Parameter types define accepted inputs; the final annotation defines the return type.
function addNumbers(left: number, right: number): number {
  return left + right;
}

// Arrow functions provide a shorter function syntax.
const multiplyNumbers = (left: number, right: number): number => left * right;

console.log(addNumbers(4, 6));
console.log(multiplyNumbers(4, 6));

// addNumbers("4", 6); // Error: the first argument must be a number.

// %% 17. OPTIONAL, DEFAULT, AND REST PARAMETERS

// Optional parameters use ?. Their value may be undefined.
function introduce(name: string, title?: string): string {
  return title ? `${name} is a ${title}.` : `This is ${name}.`;
}

// Default parameters receive a fallback when no argument is provided.
function calculatePrice(price: number, taxRate = 0.18): number {
  return price + price * taxRate;
}

// Rest parameters collect any number of arguments into an array.
function sumNumbers(...values: number[]): number {
  return values.reduce((sum, value) => sum + value, 0);
}

console.log(introduce("Vivek", "Full Stack Developer"));
console.log(calculatePrice(1_000));
console.log(sumNumbers(1, 2, 3, 4));

// %% 18. FUNCTION TYPES AND CALLBACKS

// A function type describes parameters and the returned value.
type NumberOperation = (left: number, right: number) => number;

function performOperation(
  left: number,
  right: number,
  operation: NumberOperation,
): number {
  return operation(left, right);
}

const subtraction: NumberOperation = (left, right) => left - right;
console.log(performOperation(10, 4, subtraction));
console.log(performOperation(10, 4, (left, right) => left + right));

// %% 19. FUNCTION OVERLOADS

// Overloads describe multiple valid call signatures for one implementation.
function formatInput(value: string): string;
function formatInput(value: number): string;
function formatInput(value: string | number): string {
  return typeof value === "number" ? value.toFixed(2) : value.trim();
}

console.log(formatInput("  TypeScript  "));
console.log(formatInput(42.567));

// %% 20. DESTRUCTURING AND SPREAD

const originalSettings = {
  theme: "dark",
  pageSize: 10,
  notifications: true,
};

// Object destructuring extracts properties into variables.
const { theme: settingsTheme, pageSize } = originalSettings;

// Spread creates a new object while copying or overriding properties.
const updatedSettings = { ...originalSettings, pageSize: 25 };

// Array destructuring and spread work the same way for arrays.
const [firstSkill, ...remainingSkills] = ["TypeScript", "Vue", "Python"];

console.log({ settingsTheme, pageSize, updatedSettings });
console.log({ firstSkill, remainingSkills });

// %% 21. OPTIONAL CHAINING AND NULLISH COALESCING

type CompanyEmployee = {
  name: string;
  address?: {
    city?: string;
  };
};

const companyEmployee: CompanyEmployee = { name: "Vivek" };

// Optional chaining stops safely when a value is null or undefined.
const employeeCity = companyEmployee.address?.city;

// ?? uses its fallback only for null or undefined, not for 0, false, or empty string.
const displayedCity = employeeCity ?? "City not provided";
console.log(displayedCity);

// %% 22. GENERICS

// A generic keeps the exact input type instead of replacing it with any.
function firstItem<T>(items: T[]): T | undefined {
  return items[0];
}

const firstLanguage = firstItem(["TypeScript", "Python"]); // string | undefined
const firstId = firstItem([101, 102, 103]); // number | undefined

type DataBox<T> = {
  value: T;
  updatedAt: Date;
};

const userBox: DataBox<{ id: number; name: string }> = {
  value: { id: 1, name: "Vivek" },
  updatedAt: new Date(),
};

console.log({ firstLanguage, firstId, userBox });

// %% 23. GENERIC CONSTRAINTS AND keyof

// extends constrains a generic to values with a required shape.
function showLength<T extends { length: number }>(value: T): number {
  return value.length;
}

console.log(showLength("TypeScript"));
console.log(showLength([1, 2, 3]));

// keyof creates a union of an object's property names.
function getProperty<T extends object, K extends keyof T>(
  object: T,
  key: K,
): T[K] {
  return object[key];
}

const propertyUser = { id: 1, name: "Vivek", active: true };
console.log(getProperty(propertyUser, "name"));
// getProperty(propertyUser, "email"); // Error: email is not a property of propertyUser.

// %% 24. CLASSES

// A class combines data and behavior into reusable object instances.
class BankAccount {
  // public is accessible everywhere, protected is available to subclasses,
  // and private is available only inside this class.
  public readonly accountNumber: string;
  protected owner: string;
  private balance = 0;

  constructor(accountNumber: string, owner: string) {
    this.accountNumber = accountNumber;
    this.owner = owner;
  }

  deposit(amount: number): void {
    if (amount <= 0) throw new Error("Deposit must be positive.");
    this.balance += amount;
  }

  getBalance(): number {
    return this.balance;
  }
}

const bankAccount = new BankAccount("ACC-101", "Vivek");
bankAccount.deposit(2_500);
console.log(bankAccount.accountNumber, bankAccount.getBalance());
// console.log(bankAccount.balance); // Error: balance is private.

// %% 25. INHERITANCE, ABSTRACT CLASSES, AND POLYMORPHISM

// An abstract class defines shared behavior but cannot be instantiated directly.
abstract class NotificationChannel {
  constructor(protected recipient: string) {}

  abstract send(message: string): string;

  format(message: string): string {
    return `[Notification] ${message}`;
  }
}

class EmailChannel extends NotificationChannel {
  send(message: string): string {
    return `Email to ${this.recipient}: ${this.format(message)}`;
  }
}

class SmsChannel extends NotificationChannel {
  send(message: string): string {
    return `SMS to ${this.recipient}: ${this.format(message)}`;
  }
}

const channels: NotificationChannel[] = [
  new EmailChannel("vivek@example.com"),
  new SmsChannel("+91-9999999999"),
];

for (const channel of channels) {
  console.log(channel.send("Your report is ready."));
}

// %% 26. TYPE NARROWING AND CUSTOM TYPE GUARDS

function formatIdentifier(identifier: string | number): string {
  // typeof narrows the union to one specific type in each branch.
  if (typeof identifier === "number") return `#${identifier.toFixed(0)}`;
  return identifier.toUpperCase();
}

type AdminUser = { role: "admin"; permissions: string[] };
type NormalUser = { role: "user"; email: string };
type SystemUser = AdminUser | NormalUser;

// `user is AdminUser` makes this a reusable custom type guard.
function isAdmin(user: SystemUser): user is AdminUser {
  return user.role === "admin";
}

const systemUser: SystemUser = { role: "admin", permissions: ["users:read"] };
if (isAdmin(systemUser)) console.log(systemUser.permissions);
console.log(formatIdentifier(101), formatIdentifier("employee-7"));

// %% 27. DISCRIMINATED UNIONS

// A shared literal field such as `kind` lets TypeScript identify each union member.
type Shape =
  | { kind: "circle"; radius: number }
  | { kind: "rectangle"; width: number; height: number }
  | { kind: "square"; side: number };

function calculateArea(shape: Shape): number {
  switch (shape.kind) {
    case "circle":
      return Math.PI * shape.radius ** 2;
    case "rectangle":
      return shape.width * shape.height;
    case "square":
      return shape.side ** 2;
    default: {
      const unreachable: never = shape;
      return unreachable;
    }
  }
}

console.log(calculateArea({ kind: "circle", radius: 5 }));

// %% 28. UTILITY TYPES

interface CompleteUser {
  id: number;
  name: string;
  email: string;
  passwordHash: string;
  active: boolean;
}

// Partial makes every property optional.
type UserUpdate = Partial<CompleteUser>;

// Pick selects only named properties.
type UserSummary = Pick<CompleteUser, "id" | "name" | "active">;

// Omit removes named properties.
type PublicUser = Omit<CompleteUser, "passwordHash">;

// Record builds an object with known key and value types.
type RolePermissions = Record<"admin" | "hr" | "employee", string[]>;

// Readonly makes every property immutable.
type ImmutableUser = Readonly<PublicUser>;

const userUpdate: UserUpdate = { active: false };
const userSummary: UserSummary = { id: 1, name: "Vivek", active: true };
const rolePermissions: RolePermissions = {
  admin: ["all"],
  hr: ["attendance:read", "attendance:write"],
  employee: ["attendance:own"],
};

console.log({ userUpdate, userSummary, rolePermissions });

// %% 29. typeof, keyof, AND INDEXED ACCESS TYPES

const applicationConfig = {
  environment: "development",
  port: 5173,
  debug: true,
};

// typeof captures the TypeScript type of an existing value.
type ApplicationConfig = typeof applicationConfig;

// keyof creates "environment" | "port" | "debug".
type ApplicationConfigKey = keyof ApplicationConfig;

// Indexed access gets the type of one property, which is number here.
type PortType = ApplicationConfig["port"];

const selectedConfigKey: ApplicationConfigKey = "environment";
const developmentPort: PortType = 5173;
console.log(selectedConfigKey, developmentPort);

// %% 30. MAPPED, CONDITIONAL, AND TEMPLATE LITERAL TYPES

// A mapped type transforms every property in another type.
type Nullable<T> = {
  [Key in keyof T]: T[Key] | null;
};

// A conditional type chooses a result based on another type.
type ApiValue<T> = T extends string ? { text: T } : { data: T };

// A template literal type builds exact string patterns.
type HttpMethod = "GET" | "POST" | "PATCH" | "DELETE";
type ApiRoute = `/api/${string}`;
type RequestLabel = `${HttpMethod} ${ApiRoute}`;

type NullableProfile = Nullable<{ name: string; age: number }>;
const nullableProfile: NullableProfile = { name: "Vivek", age: null };
const requestLabel: RequestLabel = "GET /api/users";
const stringApiValue: ApiValue<"ready"> = { text: "ready" };

console.log({ nullableProfile, requestLabel, stringApiValue });

// %% 31. as const, satisfies, AND TYPE ASSERTIONS

// as const keeps exact literal values and makes nested values readonly.
const routes = {
  users: "/api/users",
  attendance: "/api/attendance",
} as const;

type AppRole = "admin" | "hr" | "employee";

// satisfies checks a shape without replacing the inferred literal types.
const permissionsByRole = {
  admin: ["all"],
  hr: ["reports:read", "reports:write"],
  employee: ["profile:read"],
} satisfies Record<AppRole, string[]>;

// A type assertion tells TypeScript what you know, but it performs no runtime check.
const rawElement: unknown = { value: "Typed carefully" };
const assertedElement = rawElement as { value: string };

console.log(routes.attendance, permissionsByRole.hr, assertedElement.value);

// %% 32. ERROR HANDLING

function divideSafely(dividend: number, divisor: number): number {
  if (divisor === 0) throw new Error("Cannot divide by zero.");
  return dividend / divisor;
}

try {
  console.log(divideSafely(10, 2));
  console.log(divideSafely(10, 0));
} catch (error: unknown) {
  // Catch values are unknown, so check them before reading properties.
  if (error instanceof Error) console.log("Handled error:", error.message);
}

// A result union is useful when failure is expected and should not throw.
type Result<T> = { success: true; data: T } | { success: false; error: string };

function parsePositiveNumber(value: string): Result<number> {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0)
    return { success: false, error: "Enter a positive number." };
  return { success: true, data: number };
}

console.log(parsePositiveNumber("25"));
console.log(parsePositiveNumber("wrong"));

// %% 33. PROMISES AND async/await

type AsyncUser = { id: number; name: string };

// Promise<T> describes the value produced by future asynchronous work.
async function fetchUserExample(id: number): Promise<AsyncUser> {
  await new Promise((resolve) => setTimeout(resolve, 50));
  return { id, name: "Vivek" };
}

try {
  const asyncUser = await fetchUserExample(1);
  console.log("Async user:", asyncUser);
} catch (error: unknown) {
  if (error instanceof Error) console.error(error.message);
}

// %% 34. RUNNING ASYNC WORK IN PARALLEL

async function loadNamedValue(name: string, delay: number): Promise<string> {
  await new Promise((resolve) => setTimeout(resolve, delay));
  return `${name} loaded`;
}

// Promise.all runs independent operations together and preserves result order.
const parallelResults = await Promise.all([
  loadNamedValue("profile", 30),
  loadNamedValue("attendance", 20),
  loadNamedValue("holidays", 10),
]);

console.log(parallelResults);

// %% 35. SAFE JSON PARSING AND RUNTIME VALIDATION

type ParsedEmployee = {
  id: number;
  name: string;
};

function isParsedEmployee(value: unknown): value is ParsedEmployee {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return typeof candidate.id === "number" && typeof candidate.name === "string";
}

function parseEmployeeJson(json: string): ParsedEmployee {
  const parsed: unknown = JSON.parse(json);
  if (!isParsedEmployee(parsed)) throw new Error("Invalid employee JSON.");
  return parsed;
}

console.log(parseEmployeeJson('{"id":101,"name":"Vivek"}'));

// %% 36. Map, Set, Date, AND RegExp

// Map stores key-value pairs and supports keys of any type.
const employeeNames = new Map<number, string>();
employeeNames.set(101, "Vivek");
employeeNames.set(102, "Aarav");

// Set stores unique values only.
const uniqueDepartments = new Set(["Engineering", "HR", "Engineering"]);

// Date represents a point in time.
const lessonDate = new Date("2026-10-08T10:00:00Z");

// RegExp checks whether text matches a pattern.
const employeeCodePattern = /^EMP-\d{3}$/;

console.log(employeeNames.get(101));
console.log([...uniqueDepartments]);
console.log(lessonDate.toISOString());
console.log(employeeCodePattern.test("EMP-101"));

// %% 37. A PRACTICAL TYPED SERVICE EXAMPLE

type Product = {
  id: string;
  name: string;
  price: number;
};

type CartItem = {
  product: Product;
  quantity: number;
};

type ApiResponse<T> = {
  success: boolean;
  message: string;
  data: T;
};

function calculateCartTotal(items: CartItem[]): number {
  return items.reduce(
    (total, item) => total + item.product.price * item.quantity,
    0,
  );
}

async function loadCart(): Promise<ApiResponse<CartItem[]>> {
  const items: CartItem[] = [
    {
      product: { id: "product-1", name: "Keyboard", price: 2_500 },
      quantity: 1,
    },
    {
      product: { id: "product-2", name: "Mouse", price: 1_200 },
      quantity: 2,
    },
  ];

  return {
    success: true,
    message: "Cart loaded successfully",
    data: items,
  };
}

const cartResponse = await loadCart();
console.log(cartResponse.message);
console.log("Cart total:", calculateCartTotal(cartResponse.data));

// %% 38. MODULES

// Real projects split code into modules. Export makes a value available to other files.
export type CourseProgress = {
  completedLessons: number;
  totalLessons: number;
};

export function calculateCourseProgress(progress: CourseProgress): number {
  return (progress.completedLessons / progress.totalLessons) * 100;
}

// Another file could use:
// import { calculateCourseProgress, type CourseProgress } from "./typescript";

console.log(
  "Course progress:",
  `${calculateCourseProgress({ completedLessons: 30, totalLessons: 38 }).toFixed(1)}%`,
);

// %% 39. NEXT PRACTICE CHALLENGES

// 1. Create an Employee interface with id, name, salary, and department.
// 2. Write a function that filters employees by department.
// 3. Write a generic function that sorts objects using a keyof property.
// 4. Model loading, success, and error states with a discriminated union.
// 5. Create a class that stores attendance and calculates a compliance percentage.
// 6. Parse unknown JSON and validate it with a custom type guard.
// 7. Build a typed async function that returns ApiResponse<Employee[]>.

console.log(
  "Notebook complete. Now change the examples and break things on purpose 🔥",
);
